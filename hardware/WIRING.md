# Hardware Wiring Guide (Arduino Uno R3 + LM358 DIP-8)

> **Reconstruction Note:** The signal topology below matches the original course project schematic (`NTC`, `R1–R5`, `C1`, `LM358A/B`, `3.3 V` divider excitation, Arduino `A0`). Because the original functional schematic omitted the LM358 power pins and supply decoupling, the `+5 V` supply on **Pin 8**, `GND` on **Pin 4**, and decoupling capacitor **`C2 = 100 nF`** are documented here as **recommended reconstructed connections** that must be verified with a multimeter before connecting `VOUT` to Arduino `A0`.

Disconnect USB power before inserting or modifying breadboard wiring. Use only low-voltage DC power from the Arduino board.

---

## 1. LM358 DIP-8 Pinout

Orient the DIP-8 package with the **notch at the top** (top view, pins numbered counter-clockwise):

```text
             NOTCH
           ___   ___
   OUT A  1 |     | 8  VCC (+5 V, reconstructed)
    IN- A 2 |     | 7  OUT B (VREF ≈ 1.65 V)
    IN+ A 3 |     | 6  IN- B (shorted to Pin 7)
     GND  4 |_____| 5  IN+ B (VMID ≈ 1.65 V)
```

Verify the pinout against your specific IC datasheet (non-DIP packages or pre-built modules may differ).

---

## 2. Power Rails & Decoupling

| Rail / Component | From | To | Status & Purpose |
|---|---|---|---|
| **+5 V** | Arduino `5V` | LM358 **Pin 8 (`VCC`)** | *Reconstructed recommendation:* provides output swing headroom for LM358 |
| **GND** | Arduino `GND` | LM358 **Pin 4 (`GND`)** & breadboard GND rail | Common 0 V reference |
| **+3.3 V** | Arduino `3.3V` | Upper leg of **NTC**, upper leg of **R4** | *Original topology:* excitation for NTC divider and `VREF` divider |
| **C2 (100 nF)** | LM358 **Pin 8** | LM358 **Pin 4** (placed close to IC) | *Recommended addition (not in original BOM):* supply decoupling |

Do **not** power the NTC divider from `5 V` unless you update `DIVIDER_SUPPLY_V` in firmware and re-verify output swing. Do **not** supply the LM358 from `3.3 V` and expect `VOUT ≈ 3.2 V`, because the LM358 is not rail-to-rail (`VOH ≈ VCC − 1.5 V`).

---

## 3. Signal Connections (Pin-by-Pin)

### Stage A — NTC Voltage Divider & RC Low-Pass Filter
- **NTC (MF58 10 kΩ, β = 3950 K):** `+3.3 V` → node **`VIN`** (upper leg).
- **R1 (10 kΩ):** node **`VIN`** → `GND` (lower leg).
- **C1 (100 nF ceramic):** node **`VIN`** → `GND` (in parallel with `R1`; `fc ≈ 318 Hz` at `25 °C`).
- **`VIN` trace:** node **`VIN`** → LM358 **Pin 3 (`IN+ A`)**.

### Stage B — LM358B Buffered Reference (`VREF ≈ 1.65 V`)
- **R4 (10 kΩ):** `+3.3 V` → node **`VMID`**.
- **R5 (10 kΩ):** node **`VMID`** → `GND`.
- **`VMID` trace:** node **`VMID`** → LM358 **Pin 5 (`IN+ B`)**.
- **Unity-gain feedback:** LM358 **Pin 7 (`OUT B`)** → LM358 **Pin 6 (`IN- B`)**.
- **`VREF` output:** LM358 **Pin 7** → first lead of **R2**.

### Stage C — LM358A Level-Shifting Non-Inverting Amplifier (Gain = 1.56)
- **R2 (10 kΩ):** LM358 **Pin 7 (`VREF`)** → LM358 **Pin 2 (`IN- A`, net `INV_A`)**.
- **R3 (5.6 kΩ):** LM358 **Pin 1 (`OUT A`)** → LM358 **Pin 2 (`IN- A`, net `INV_A`)**.
- **`VOUT` trace:** LM358 **Pin 1 (`OUT A`)** → Arduino Uno **`A0`** *(connect only after multimeter verification below)*.

---

## 4. Net Cross-Check Table

| Net | Connected Pins / Leads |
|---|---|
| `GND` | Arduino `GND`, LM358 Pin 4, `R1` bottom, `R5` bottom, `C1` bottom, `C2` bottom |
| `+5V` | Arduino `5V`, LM358 Pin 8, `C2` top |
| `+3V3` | Arduino `3.3V`, `NTC` top, `R4` top |
| `VIN` | `NTC` bottom, `R1` top, `C1` top, LM358 Pin 3 |
| `VMID` | `R4` bottom, `R5` top, LM358 Pin 5 |
| `VREF` | LM358 Pin 7, LM358 Pin 6, `R2` first lead |
| `INV_A` | LM358 Pin 2, `R2` second lead, `R3` first lead |
| `VOUT` | LM358 Pin 1, `R3` second lead, Arduino `A0` |

---

## 5. Safe Power-Up & Verification Checklist

1. **Unpowered continuity check:** Verify there is no short between `+5 V` and `GND` or between `+3.3 V` and `GND`, and confirm breadboard power rails are continuous.
2. **Disconnect `VOUT` from `A0`**, then connect USB to the Arduino Uno.
3. Measure LM358 **Pin 8** (`≈ 5.0 V`) and **Pin 4** (`≈ 0 V`).
4. Measure **Pin 5 (`VMID`)** and **Pin 7 (`VREF`)**; expect `≈ 1.65 V`.
5. Measure **Pin 3 (`VIN`)** at room temperature (`~25 °C`); expect `≈ 1.65 V`.
6. Measure **Pin 1 (`VOUT`)**; near `25 °C` expect `VOUT ≈ VIN ≈ 1.65 V`, and confirm `0 V < VOUT < 5.0 V`.
7. Disconnect USB, connect **`VOUT` → Arduino `A0`**, reconnect USB, and upload `firmware/ntc_temperature_monitor/ntc_temperature_monitor.ino`.
8. For accurate hardware calibration, record your measured `+3.3 V` (`DIVIDER_SUPPLY_V`), `+5 V` (`ADC_REFERENCE_V`), and Pin 7 (`VREF_V`) values and update the constants in firmware.

**Safety:** Disconnect power immediately if the LM358 becomes hot or `VOUT` behaves abnormally.

---

## 6. Quick Troubleshooting

- **`ERROR: invalid ADC / voltage / resistance`:** Check that the NTC is on the **upper** leg (`+3.3 V → VIN`) and `R1` on the **lower** leg (`VIN → GND`), confirm LM358 orientation (`Pin 8 = +5 V`, `Pin 4 = GND`), and verify `Pin 7` is tied to `Pin 6`.
- **`VOUT` flattens near `~3.0–3.5 V` at high temperature:** The LM358 output stage is approaching its positive swing ceiling (`VCC − 1.5 V`). Measure `VOUT` with a multimeter rather than adjusting Steinhart–Hart coefficients to mask saturation.
- **Noisy readings:** Keep signal leads short, ensure common `GND`, verify `C1 = 100 nF` is between `VIN` and `GND`, and add `C2 = 100 nF` across LM358 power pins.
