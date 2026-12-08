# NTC Temperature Monitoring — Arduino Uno & LM358

[![Arduino Uno Compile & Math Checks](https://github.com/tranduclong24102005-dot/NTC-Temperature-Monitoring-Arduino-LM358/actions/workflows/arduino-compile.yml/badge.svg)](https://github.com/tranduclong24102005-dot/NTC-Temperature-Monitoring-Arduino-LM358/actions/workflows/arduino-compile.yml)
![Arduino Uno](https://img.shields.io/badge/Arduino-Uno%20R3%20%28AVR%29-00979D?style=flat-square)
![Analog](https://img.shields.io/badge/Analog-LM358%20%2B%20NTC%2010k-1D4ED8?style=flat-square)
![Python 3](https://img.shields.io/badge/Verification-Python%203%20stdlib-3776AB?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-16A34A?style=flat-square)

An embedded analog-to-digital temperature measurement system built around an **NTC MF58 10 kΩ (β = 3950 K)** thermistor, an **LM358** dual op-amp signal-conditioning stage, an **Arduino Uno R3** 10-bit ADC, exponential moving average (**EMA**) smoothing, and **Steinhart–Hart** linearization. Includes build-ready Arduino firmware, engineering schematics, pin-by-pin wiring verification, and zero-dependency Python calibration and numerical verification tools.

<p align="center">
  <img src="media/prototype.jpg" alt="Original Arduino Uno and LM358 NTC breadboard prototype" width="600">
</p>

## Key Technical Features

- **Analog Signal Conditioning (`LM358`):** Combines a `3.3 V` NTC voltage divider (`R1 = 10 kΩ`), shunt RC filter (`C1 = 100 nF`), buffered `1.65 V` voltage reference (`LM358B`), and a non-inverting level-shifting amplifier (`LM358A`, gain `1.56`) to expand the temperature voltage span before digitization.
- **Digital Filtering & Non-Linear Conversion:** Samples Arduino `A0` every `500 ms` (`9600 baud` Serial output), initializes an EMA filter (`α = 0.1`) directly on the first reading to prevent zero-ramp lag, inverts the hardware transfer function, and computes temperature via the 3-term Steinhart–Hart equation with domain guards against saturated ADC codes and non-physical values.
- **Reproducible Calibration & Verification:** Standard-library Python tools (`scripts/calibrate_steinhart_hart.py`, `scripts/verify_math.py`) perform exact 3-point Steinhart–Hart fitting and validate all divider, amplifier, RC, EMA, and firmware-constant equations in CI.

---

## System Architecture

```mermaid
flowchart LR
    T["Temperature (°C)"] --> NTC["NTC MF58 10 kΩ<br/>3.3 V Divider (R1=10 kΩ)"]
    NTC --> RC["RC Low-Pass Filter<br/>C1 = 100 nF (fc ≈ 318 Hz)"]
    RC --> AMP["LM358A Amplifier<br/>Gain = 1.56 (R2=10 kΩ, R3=5.6 kΩ)"]
    REF["LM358B Buffered VREF<br/>1.65 V (R4=R5=10 kΩ)"] --> AMP
    AMP --> ADC["Arduino Uno R3<br/>10-bit ADC A0 (AVcc ≈ 5 V)"]
    ADC --> EMA["EMA Filter<br/>α = 0.1 (500 ms)"]
    EMA --> SH["Inverse Model +<br/>Steinhart–Hart"]
    SH --> OUT["Serial Monitor<br/>9600 baud (°C)"]
```

---

## Circuit Schematics

The schematics below standardize the original project topology (`NTC`, `R1–R5`, `C1`, `LM358A/B`, `3.3 V` divider excitation, Arduino `A0`) with complete DIP-8 pin numbers and clearly distinguish **reconstructed power/decoupling recommendations** (`Pin 8 = +5 V`, `Pin 4 = GND`, `C2 = 100 nF`) that were omitted from the original functional drawing.

### 1. NTC Divider & LM358 Signal Conditioning
<p align="center">
  <img src="media/circuit-schematic.png" alt="NTC Temperature Measurement and LM358 Signal Conditioning Schematic" width="840">
</p>

### 2. RC Low-Pass Filter & Thevenin Equivalent
<p align="center">
  <img src="media/rc-filter.png" alt="RC Low-Pass Filter at VIN and Small-Signal Thevenin Equivalent" width="780">
</p>

---

## Hardware Components & Wiring Reference

See [hardware/WIRING.md](hardware/WIRING.md) for the complete LM358 DIP-8 pinout, net cross-check list, multimeter verification sequence, and troubleshooting guide, and [hardware/BOM.csv](hardware/BOM.csv) for the full bill of materials.

| Component | Value / Model | Role & Connection Summary |
|---|---|---|
| Microcontroller | Arduino Uno R3 | Reads `VOUT` on `A0` (10-bit ADC, `DEFAULT` `AVcc ≈ 5 V`); outputs Serial at `9600 baud` |
| Thermistor | NTC MF58 `10 kΩ`, `β = 3950 K` | Upper leg of `3.3 V` divider (`+3.3 V → VIN`) |
| Op-Amp | LM358 (DIP-8) | `U1B` (Pins 5–7) buffers `VREF ≈ 1.65 V`; `U1A` (Pins 1–3) amplifies `VIN` (`G = 1.56`); *reconstructed power:* Pin 8 `+5 V`, Pin 4 `GND` |
| Resistors | `R1, R2, R4, R5 = 10 kΩ`; `R3 = 5.6 kΩ` | `R1` lower NTC divider; `R4/R5` reference divider; `R2/R3` amplifier gain network |
| Capacitors | `C1 = 100 nF` *(orig.)*; `C2 = 100 nF` *(rec.)* | `C1` across `VIN ↔ GND` (RC filter); `C2` across `Pin 8 ↔ Pin 4` (recommended decoupling) |

---

## Signal Processing & Mathematical Model

1. **NTC Voltage Divider (`3.3 V` excitation, NTC on upper leg):**
   $$V_{\text{IN}} = V_{\text{DIVIDER}} \cdot \frac{R_1}{R_1 + R_{\text{NTC}}}, \qquad R_{\text{NTC}} = R_1 \left(\frac{V_{\text{DIVIDER}}}{V_{\text{IN}}} - 1\right)$$
2. **RC Low-Pass Cutoff at `25 °C` (`R_NTC = R1 = 10 kΩ`):**
   $$R_{\text{eq}} = R_{\text{NTC}} \parallel R_1 = 5.0\text{ k}\Omega, \qquad f_c = \frac{1}{2\pi R_{\text{eq}} C_1} \approx 318.3\text{ Hz}$$
3. **LM358A Forward & Inverse Transfer Function (`R3 / R2 = 0.56`, Gain `= 1.56`):**
   $$V_{\text{OUT}} = 1.56\,V_{\text{IN}} - 0.56\,V_{\text{REF}}, \qquad V_{\text{IN}} = \frac{V_{\text{OUT}} + 0.56\,V_{\text{REF}}}{1.56}$$
   *(Theoretical Beta-model span from `−3.35 °C` to `60 °C`: `VIN = 0.657 → 2.643 V`, `VOUT = 0.101 → 3.199 V`; at `25 °C`, `VIN = VREF = VOUT = 1.650 V`.)*
4. **ADC Scaling & EMA Filter (`α = 0.1`, `500 ms` period):**
   $$\text{EMA}[k] = 0.1 \cdot \text{ADC}[k] + 0.9 \cdot \text{EMA}[k-1], \qquad V_{\text{OUT}} = \frac{\text{EMA}[k]}{1023} \cdot V_{\text{ADC\_REF}}$$
5. **Steinhart–Hart Conversion:**
   $$\frac{1}{T(\text{K})} = A + B \ln(R_{\text{NTC}}) + C \left(\ln(R_{\text{NTC}})\right)^3, \qquad T(^\circ\text{C}) = T(\text{K}) - 273.15$$
   Firmware nominal constants (preserved from the original report): `A = 0.001129148`, `B = 0.000234125`, `C = 0.0000000876741`.

---

## Quick Start & Firmware Installation

### 1. Clone the Repository

```bash
git clone https://github.com/tranduclong24102005-dot/NTC-Temperature-Monitoring-Arduino-LM358.git
cd NTC-Temperature-Monitoring-Arduino-LM358
```

### 2. Compile & Upload Arduino Uno Firmware

Verified with **`arduino-cli` 1.6.0** and **Arduino AVR Boards `1.8.8`** (`arduino:avr:uno`, no external libraries required):

```bash
arduino-cli core update-index
arduino-cli core install arduino:avr@1.8.8
arduino-cli compile --fqbn arduino:avr:uno firmware/ntc_temperature_monitor
```

Or open [firmware/ntc_temperature_monitor/ntc_temperature_monitor.ino](firmware/ntc_temperature_monitor/ntc_temperature_monitor.ino) in **Arduino IDE**, select **Arduino Uno**, upload, and open **Serial Monitor at `9600 baud`** (readings print every `500 ms`).

### 3. Run Python Verification & Calibration Tools

```bash
python scripts/verify_math.py
python scripts/calibrate_steinhart_hart.py data/calibration_points_from_report.csv
```

---

## Calibration Workflow

1. Measure actual circuit voltages (`DIVIDER_SUPPLY_V`, `ADC_REFERENCE_V`, and `VREF_V` at LM358 Pin 7) with a multimeter and update the constants in `ntc_temperature_monitor.ino`.
2. Record three steady-state `(temp_c, resistance_ohm)` points spanning your target range (see [data/calibration_points_from_report.csv](data/calibration_points_from_report.csv) for format and [data/measurement_template.csv](data/measurement_template.csv) for logging).
3. Fit `SH_A`, `SH_B`, and `SH_C` using `scripts/calibrate_steinhart_hart.py`, then evaluate accuracy on **independent test temperatures** not used in the 3-point fit.

> **Note on Reported Coefficients:** The firmware retains the original report's published constants (`SH_A/B/C`), which approximate the three reported calibration points (`8 °C`, `29 °C`, `52 °C`) within `< 0.1 °C`, rather than silently overwriting them with an exact algebraic 3-point refit.

---

## Experimental Results

The original physical prototype was evaluated against an **LM35** reference sensor at three reported temperatures ([data/comparison_from_report.csv](data/comparison_from_report.csv)):

| LM35 Reference (°C) | NTC Measurement (°C) | Signed Error `T_NTC − T_LM35` (°C) | Absolute Error (°C) |
|---:|---:|---:|---:|
| 8.4 | 8.6 | +0.2 | 0.2 |
| 29.8 | 29.7 | −0.1 | 0.1 |
| 51.3 | 51.0 | −0.3 | 0.3 |

- **Reported 3-Point Summary:** Mean Absolute Error (`MAE`) = **`0.2 °C`**; maximum absolute difference at these three points = **`0.3 °C`**.
- **Step Response (Original Report):** Transition from `7 °C` to `60 °C` settled in `~20 s`, yielding a whole-system first-order estimate `τ ≈ 4 s` (`t_s ≈ 5τ`, reflecting thermal mass plus EMA lag rather than intrinsic thermistor `τ` alone).

<p align="center">
  <img src="media/temperature-comparison.png" alt="Reported NTC vs LM35 comparison and signed error chart" width="840">
</p>

*Historical Serial Monitor capture from the original prototype evaluation (`Nhiet do` = Temperature in Vietnamese; `Vout ≈ 1.780 V`, `27.3 °C`):*

<p align="center">
  <img src="media/serial-monitor-output.png" alt="Historical Arduino Serial Monitor output from the original prototype" width="540">
</p>

---

## Automated Verification & Limitations

- **Current Software Verification:** GitHub Actions (`.github/workflows/arduino-compile.yml`) compiles the firmware for `arduino:avr:uno` (`arduino:avr@1.8.8`), executes all **12 Python unit tests** in `scripts/verify_math.py` (divider, LM358 transfer, RC cutoff, EMA, Steinhart–Hart fitting, non-finite/singular/malformed-CSV input rejection, CSV consistency, and firmware-constant matching), and runs `calibrate_steinhart_hart.py` on the published CSV. These checks verify compilation and mathematical consistency—they do **not** execute compiled AVR code on physical hardware.
- **Hardware & Calibration Limitations:**
  - **LM358 Output Swing:** The LM358 is not rail-to-rail (`VOH ≈ VCC − 1.5 V`); at `5 V` supply, outputs near `3.2 V` (`60 °C`) may approach saturation depending on load and chip tolerances.
  - **Nominal References:** USB `5 V` (`AVcc`) and `3.3 V` regulator tolerances directly impact uncalibrated readings; hardware calibration requires measuring actual rail voltages.
  - **Three-Point Evidence Scope:** The `±0.3 °C` maximum deviation applies strictly to the three reported comparison points and is **not** a certified full-range accuracy specification.
  - **Filtering & Reconstructed Power:** The `~318 Hz` RC cutoff attenuates high-frequency noise (varying with `R_NTC`) and is not an anti-aliasing filter for the `2 Hz` (`500 ms`) loop; reconstructed `LM358` supply pins and `C2` decoupling must be confirmed when rebuilding on hardware.

---

## Project Contributions & Acknowledgments

- **Trần Đức Long — Project Lead & Repository Maintainer:** Hardware/firmware design, experimental evaluation, firmware reconstruction, English documentation, schematics, Python verification tooling, and repository maintenance.
- **Lê Minh Hiển — Co-author:** Contributed to the original project research, circuit design, hardware implementation, Arduino programming, and experimental evaluation.

---

## License & Content Notice

Newly authored source code, Python scripts, technical documentation, and vector diagrams are released under the [MIT License](LICENSE) to the extent the publishing author(s) have the legal right to license them. Original group prototype photographs, historical media attribution, and licensing scope details are documented in [CONTENT_NOTICE.md](CONTENT_NOTICE.md).
