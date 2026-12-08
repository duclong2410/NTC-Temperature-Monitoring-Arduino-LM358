#!/usr/bin/env python3
"""Fit Steinhart-Hart coefficients (A, B, C) from three (temp_c, resistance_ohm) points.

Usage:
    python scripts/calibrate_steinhart_hart.py data/calibration_points_from_report.csv

Uses Python's standard library only (no third-party dependencies).
"""
import csv
import math
import sys
from pathlib import Path


def solve_linear_3x3(matrix, values):
    """Solve a 3x3 linear system using Gaussian elimination with partial pivoting."""
    if len(matrix) != 3 or len(values) != 3 or any(len(row) != 3 for row in matrix):
        raise ValueError("Expected a 3x3 linear system")
    if any(not math.isfinite(x) for row in matrix for x in row) or any(
        not math.isfinite(v) for v in values
    ):
        raise ValueError("Linear system contains non-finite values")

    augmented = [list(row) + [value] for row, value in zip(matrix, values)]
    for column in range(3):
        pivot = max(range(column, 3), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-18:
            raise ValueError("Singular or ill-conditioned three-point calibration")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        scale = augmented[column][column]
        for k in range(column, 4):
            augmented[column][k] /= scale
        for row in range(3):
            if row == column:
                continue
            multiplier = augmented[row][column]
            for k in range(column, 4):
                augmented[row][k] -= multiplier * augmented[column][k]

    solution = [augmented[i][3] for i in range(3)]
    if any(not math.isfinite(x) for x in solution):
        raise ValueError("Solved coefficients are non-finite")
    return solution


def sh_temp_c(r_ohm, a, b, c):
    """Convert NTC resistance (Ohm) to temperature (deg C) via Steinhart-Hart."""
    if not all(math.isfinite(v) for v in (r_ohm, a, b, c)):
        raise ValueError("Resistance and coefficients must be finite")
    if r_ohm <= 0.0:
        raise ValueError("Resistance must be strictly positive")
    ln_r = math.log(r_ohm)
    inv_kelvin = a + b * ln_r + c * (ln_r ** 3)
    if not math.isfinite(inv_kelvin) or inv_kelvin <= 0.0:
        raise ValueError("Invalid inverse temperature; check coefficients")
    return 1.0 / inv_kelvin - 273.15


def fit_steinhart_hart(points):
    """Fit exact Steinhart-Hart A, B, C coefficients to three (temp_c, resistance_ohm) pairs."""
    if len(points) != 3:
        raise ValueError("Expected exactly 3 calibration points")
    for temp_c, resistance_ohm in points:
        if not (math.isfinite(temp_c) and math.isfinite(resistance_ohm)):
            raise ValueError("Calibration points must contain finite numeric values")
        if resistance_ohm <= 0.0 or temp_c <= -273.15:
            raise ValueError("Resistance must be positive; temperature must exceed -273.15 C")

    resistances = [r for _, r in points]
    if len(set(resistances)) != 3:
        raise ValueError("Calibration resistances must be three distinct values")

    matrix = [[1.0, math.log(r), math.log(r) ** 3] for _, r in points]
    right_hand_side = [1.0 / (t + 273.15) for t, _ in points]
    return solve_linear_3x3(matrix, right_hand_side)


def load_calibration_points(file_path):
    """Load and validate (temp_c, resistance_ohm) rows from a CSV file."""
    with Path(file_path).open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        if not reader.fieldnames or not {"temp_c", "resistance_ohm"}.issubset(reader.fieldnames):
            raise ValueError("CSV must contain 'temp_c' and 'resistance_ohm' columns")
        points = []
        for row_number, row in enumerate(reader, start=2):
            extra = row.get(None)
            if extra and any(cell.strip() for cell in extra if cell is not None):
                raise ValueError(f"Row {row_number}: unexpected extra CSV columns")
            raw_temp = row.get("temp_c")
            raw_res = row.get("resistance_ohm")
            if raw_temp is None or raw_res is None:
                raise ValueError(
                    f"Row {row_number}: missing required 'temp_c' or 'resistance_ohm' field"
                )
            temp_str = raw_temp.strip()
            res_str = raw_res.strip()
            if not temp_str or not res_str:
                raise ValueError(
                    f"Row {row_number}: empty 'temp_c' or 'resistance_ohm' field"
                )
            try:
                temp_val = float(temp_str)
                res_val = float(res_str)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Row {row_number}: invalid numeric value for 'temp_c' or 'resistance_ohm'"
                ) from exc
            points.append((temp_val, res_val))
        return points


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python scripts/calibrate_steinhart_hart.py PATH_TO_3_POINTS.csv")
        return 2

    try:
        points = load_calibration_points(args[0])
        a, b, c = fit_steinhart_hart(points)
        print("Steinhart-Hart coefficients fitted to input calibration points:")
        print(f"const float SH_A = {a:.15g}f;")
        print(f"const float SH_B = {b:.15g}f;")
        print(f"const float SH_C = {c:.15g}f;")
        print("\nIn-sample fit check (not independent validation):")
        for temp_c, resistance_ohm in points:
            computed = sh_temp_c(resistance_ohm, a, b, c)
            print(
                f"R={resistance_ohm:10.1f} ohm | reference={temp_c:7.3f} C | fitted={computed:7.3f} C"
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
