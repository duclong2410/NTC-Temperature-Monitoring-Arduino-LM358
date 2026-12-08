#!/usr/bin/env python3
"""Numerical verification suite for the NTC divider, LM358 stage, EMA, and Steinhart-Hart model.

These tests verify the documented mathematical equations, boundary guards, three-point
calibration solver, published CSV datasets, and firmware constant consistency. They do
not execute compiled Arduino AVR firmware on physical hardware.
"""
import csv
import io
import math
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from calibrate_steinhart_hart import (  # noqa: E402
    fit_steinhart_hart,
    load_calibration_points,
    main as calibrate_main,
    sh_temp_c,
    solve_linear_3x3,
)

# Nominal electrical and Steinhart-Hart model constants matching firmware
R25_OHM = 10000.0
BETA_K = 3950.0
DIVIDER_SUPPLY_V = 3.3
ADC_REFERENCE_V = 5.0
VREF_V = 1.65
R1_OHM = 10000.0
R2_OHM = 10000.0
R3_OHM = 5600.0
C1_FARAD = 100e-9
EMA_ALPHA = 0.1
SH_A = 0.001129148
SH_B = 0.000234125
SH_C = 0.0000000876741


def ntc_from_beta(temp_c):
    if not math.isfinite(temp_c) or temp_c <= -273.15:
        raise ValueError("Temperature must be finite and above absolute zero")
    return R25_OHM * math.exp(BETA_K * (1.0 / (temp_c + 273.15) - 1.0 / 298.15))


def vin_from_ntc(resistance_ohm):
    if not math.isfinite(resistance_ohm) or resistance_ohm <= 0.0:
        raise ValueError("NTC resistance must be finite and positive")
    return DIVIDER_SUPPLY_V * R1_OHM / (R1_OHM + resistance_ohm)


def ntc_from_vin(vin):
    if not math.isfinite(vin) or vin <= 0.0 or vin >= DIVIDER_SUPPLY_V:
        raise ValueError("Divider voltage Vin must be finite and strictly inside (0, V_DIVIDER)")
    return R1_OHM * (DIVIDER_SUPPLY_V / vin - 1.0)


def vout_from_vin(vin):
    if not math.isfinite(vin):
        raise ValueError("Input voltage Vin must be finite")
    ratio = R3_OHM / R2_OHM
    return vin * (1.0 + ratio) - VREF_V * ratio


def vin_from_vout(vout):
    if not math.isfinite(vout):
        raise ValueError("Output voltage Vout must be finite")
    ratio = R3_OHM / R2_OHM
    return (vout + VREF_V * ratio) / (1.0 + ratio)


def steinhart_temp_c(resistance_ohm):
    return sh_temp_c(resistance_ohm, SH_A, SH_B, SH_C)


def adc_to_temperature_model(adc):
    """Python mirror of the firmware's guarded ADC-to-temperature conversion pipeline."""
    if not math.isfinite(adc) or adc <= 0.0 or adc >= 1023.0:
        return None
    v_out = (adc / 1023.0) * ADC_REFERENCE_V
    v_in = vin_from_vout(v_out)
    if v_in <= 0.0 or v_in >= DIVIDER_SUPPLY_V:
        return None
    r_ntc = ntc_from_vin(v_in)
    if r_ntc <= 0.0:
        return None
    ln_r = math.log(r_ntc)
    inv_kelvin = SH_A + SH_B * ln_r + SH_C * (ln_r ** 3)
    if inv_kelvin <= 0.0:
        return None
    kelvin = 1.0 / inv_kelvin
    if kelvin <= 0.0 or kelvin >= 1000.0:
        return None
    return v_out, v_in, r_ntc, kelvin - 273.15


def run_ema(samples, alpha=EMA_ALPHA):
    """Apply the firmware's EMA filter (direct first-sample initialization)."""
    out = []
    state = None
    for sample in samples:
        state = float(sample) if state is None else alpha * float(sample) + (1.0 - alpha) * state
        out.append(state)
    return out


class FormulaAndCalibrationTests(unittest.TestCase):
    def test_nominal_operating_point_at_25c(self):
        ntc = ntc_from_beta(25.0)
        self.assertAlmostEqual(ntc, 10000.0, places=5)
        self.assertAlmostEqual(vin_from_ntc(ntc), 1.65, places=5)
        self.assertAlmostEqual(vout_from_vin(1.65), 1.65, places=5)
        self.assertAlmostEqual(steinhart_temp_c(10000.0), 25.0, delta=0.2)

    def test_lm358_forward_and_inverse_transfer_consistency(self):
        self.assertAlmostEqual(1.0 + R3_OHM / R2_OHM, 1.56, places=9)
        for vin in (0.657, 1.20, 1.65, 2.20, 2.643):
            with self.subTest(vin=vin):
                vout = vout_from_vin(vin)
                self.assertAlmostEqual(vin_from_vout(vout), vin, places=12)

    def test_rc_low_pass_cutoff_at_25c(self):
        r_thevenin = (R1_OHM * R25_OHM) / (R1_OHM + R25_OHM)
        fc_hz = 1.0 / (2.0 * math.pi * r_thevenin * C1_FARAD)
        self.assertAlmostEqual(r_thevenin, 5000.0, places=6)
        self.assertAlmostEqual(fc_hz, 318.31, delta=0.1)

    def test_ideal_voltage_monotonic_across_design_range(self):
        temps = [-3.35, 25.0, 60.0]
        vouts = [vout_from_vin(vin_from_ntc(ntc_from_beta(t))) for t in temps]
        self.assertTrue(vouts[0] < vouts[1] < vouts[2])
        self.assertAlmostEqual(vouts[0], 0.101, delta=0.01)
        self.assertAlmostEqual(vouts[2], 3.199, delta=0.01)

    def test_forward_and_inverse_adc_pipeline(self):
        for temp_c in (8.0, 25.0, 29.0, 52.0, 60.0):
            with self.subTest(temp_c=temp_c):
                r_ntc = ntc_from_beta(temp_c)
                v_in = vin_from_ntc(r_ntc)
                v_out = vout_from_vin(v_in)
                adc = (v_out / ADC_REFERENCE_V) * 1023.0
                result = adc_to_temperature_model(adc)
                self.assertIsNotNone(result)
                rec_vout, rec_vin, rec_r, rec_t = result
                self.assertAlmostEqual(rec_vout, v_out, places=9)
                self.assertAlmostEqual(rec_vin, v_in, places=9)
                self.assertAlmostEqual(rec_r, r_ntc, delta=1e-6)
                self.assertAlmostEqual(rec_t, temp_c, delta=0.5)

    def test_reported_firmware_coefficients_approximate_reported_points(self):
        csv_path = REPO_ROOT / "data" / "calibration_points_from_report.csv"
        points = load_calibration_points(csv_path)
        self.assertEqual(points, [(8.0, 21916.0), (29.0, 8395.0), (52.0, 3345.0)])
        for temperature, resistance in points:
            with self.subTest(reference_c=temperature):
                self.assertAlmostEqual(steinhart_temp_c(resistance), temperature, delta=0.1)

    def test_three_point_calibration_exact_fit_on_published_csv(self):
        csv_path = REPO_ROOT / "data" / "calibration_points_from_report.csv"
        points = load_calibration_points(csv_path)
        a, b, c = fit_steinhart_hart(points)
        for ref_temp, r_ohm in points:
            with self.subTest(ref_temp=ref_temp):
                self.assertAlmostEqual(sh_temp_c(r_ohm, a, b, c), ref_temp, places=9)

    def test_ema_filter_direct_init_and_convergence(self):
        ema = run_ema([500.0, 600.0, 600.0, 600.0])
        self.assertEqual(ema[0], 500.0)
        self.assertAlmostEqual(ema[1], 510.0, places=9)
        self.assertAlmostEqual(ema[2], 519.0, places=9)
        self.assertTrue(ema[0] < ema[1] < ema[2] < ema[3] < 600.0)

    def test_invalid_non_finite_and_singular_inputs_rejected(self):
        # Saturated and non-finite ADC readings
        for bad_adc in (0.0, -1.0, 1023.0, 1024.0, float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad_adc=bad_adc):
                self.assertIsNone(adc_to_temperature_model(bad_adc))

        # Out-of-domain divider voltages
        for bad_vin in (0.0, -0.5, DIVIDER_SUPPLY_V, 3.5, float("nan")):
            with self.subTest(bad_vin=bad_vin):
                with self.assertRaises(ValueError):
                    ntc_from_vin(bad_vin)

        # Invalid resistances and inverse Kelvin domain
        for bad_r in (0.0, -100.0, float("nan"), float("inf")):
            with self.subTest(bad_r=bad_r):
                with self.assertRaises(ValueError):
                    sh_temp_c(bad_r, SH_A, SH_B, SH_C)
        with self.assertRaises(ValueError):
            sh_temp_c(10000.0, -1.0, 0.0, 0.0)

        # Singular, wrong-length, and non-finite 3-point calibration inputs
        with self.assertRaises(ValueError):
            fit_steinhart_hart([(8.0, 10000.0), (29.0, 10000.0), (52.0, 3345.0)])
        with self.assertRaises(ValueError):
            fit_steinhart_hart([(8.0, 21916.0), (29.0, 8395.0)])
        with self.assertRaises(ValueError):
            fit_steinhart_hart([(float("nan"), 21916.0), (29.0, 8395.0), (52.0, 3345.0)])
        with self.assertRaises(ValueError):
            fit_steinhart_hart([(8.0, float("inf")), (29.0, 8395.0), (52.0, 3345.0)])
        with self.assertRaises(ValueError):
            solve_linear_3x3([[1, 2, 3], [2, 4, 6], [3, 6, 9]], [1, 2, 3])

    def test_firmware_constants_match_verified_model(self):
        ino_path = REPO_ROOT / "firmware" / "ntc_temperature_monitor" / "ntc_temperature_monitor.ino"
        source = ino_path.read_text(encoding="utf-8")
        expected = {
            "DIVIDER_SUPPLY_V": DIVIDER_SUPPLY_V,
            "ADC_REFERENCE_V": ADC_REFERENCE_V,
            "VREF_V": VREF_V,
            "R1_OHM": R1_OHM,
            "R2_OHM": R2_OHM,
            "R3_OHM": R3_OHM,
            "SH_A": SH_A,
            "SH_B": SH_B,
            "SH_C": SH_C,
            "EMA_ALPHA": EMA_ALPHA,
        }
        for name, expected_value in expected.items():
            match = re.search(rf"const\s+float\s+{name}\s*=\s*([0-9.eE+-]+)f;", source)
            self.assertIsNotNone(match, f"Missing firmware constant: {name}")
            self.assertAlmostEqual(float(match.group(1)), expected_value, places=12)

    def test_published_experimental_comparison_csv_metrics(self):
        csv_path = REPO_ROOT / "data" / "comparison_from_report.csv"
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fp:
            rows = list(csv.DictReader(fp))
        self.assertEqual(len(rows), 3)
        expected_rows = [(8.4, 8.6, 0.2), (29.8, 29.7, -0.1), (51.3, 51.0, -0.3)]
        abs_errors = []
        for row, (exp_ref, exp_ntc, exp_diff) in zip(rows, expected_rows):
            ref = float(row["reference_lm35_c"])
            ntc = float(row["measured_ntc_c"])
            diff = float(row["difference_ntc_minus_lm35_c"])
            self.assertAlmostEqual(ref, exp_ref, places=6)
            self.assertAlmostEqual(ntc, exp_ntc, places=6)
            self.assertAlmostEqual(ntc - ref, diff, places=6)
            self.assertAlmostEqual(diff, exp_diff, places=6)
            abs_errors.append(abs(diff))
        self.assertAlmostEqual(sum(abs_errors) / len(abs_errors), 0.2, places=6)
        self.assertAlmostEqual(max(abs_errors), 0.3, places=6)

    def test_malformed_csv_inputs_handled_cleanly_without_tracebacks(self):
        malformed_cases = {
            "truncated_missing_column": "temp_c,resistance_ohm\n8\n29,8395\n52,3345\n",
            "empty_value": "temp_c,resistance_ohm\n8,\n29,8395\n52,3345\n",
            "whitespace_only": "temp_c,resistance_ohm\n   ,21916\n29,8395\n52,3345\n",
            "non_numeric": "temp_c,resistance_ohm\nabc,21916\n29,8395\n52,3345\n",
            "missing_header": "t,r\n8,21916\n29,8395\n52,3345\n",
            "extra_column": "temp_c,resistance_ohm\n8,21916,999\n29,8395\n52,3345\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for label, content in malformed_cases.items():
                with self.subTest(case=label):
                    bad_csv = Path(tmp) / f"{label}.csv"
                    bad_csv.write_text(content, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_calibration_points(bad_csv)
                    out_buf, err_buf = io.StringIO(), io.StringIO()
                    with redirect_stdout(out_buf), redirect_stderr(err_buf):
                        exit_code = calibrate_main([str(bad_csv)])
                    self.assertEqual(exit_code, 1)
                    self.assertIn("ERROR:", err_buf.getvalue())
                    self.assertNotIn("Traceback", err_buf.getvalue())

        # Valid published CSV continues to exit cleanly with code 0
        valid_csv = REPO_ROOT / "data" / "calibration_points_from_report.csv"
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            exit_code = calibrate_main([str(valid_csv)])
        self.assertEqual(exit_code, 0)
        self.assertEqual(err_buf.getvalue(), "")
        self.assertIn("const float SH_A =", out_buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
