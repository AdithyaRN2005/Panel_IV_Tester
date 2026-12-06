# Solar Panel I-V Curve Tester (`Panel_IV_Tester`)

Hardware design, LTspice simulations, Python data acquisition and analysis scripts, presentation slides, and experimental I-V curve datasets for characterizing solar photovoltaic (PV) panels.

> **Note:** The dataset in `Readings/` contains experimental measurements of 2 solar panels: **UTL590-144GT** and **LoomSolar 40W**.

---

## Repository Structure

```text
Panel_IV_Tester/
├── Code/
│   ├── Compare_Scope_ADC_Datasheet_MPP.py
│   ├── Plot_IV.py
│   └── Read_IV.py
├── KiCAD/
│   ├── PCB_3x_1_Main Circuit.zip
│   └── PCB_3x_2_Cap Bank.zip
├── PPT/
├── Readings/
│   ├── Loom_Solar/
│   │   ├── Nov16/
│   │   │   └── Scope/
│   │   └── Nov17/
│   └── UTL590-144GT/
│       ├── Nov17/
│       ├── Nov18/
│       ├── Nov19/
│       ├── Oct04/
│       ├── Oct23/
│       ├── Oct24/
│       ├── Oct25/
│       ├── Oct26/
│       ├── Oct30/
│       ├── Oct31/
│       ├── Other/
│       ├── Sep 07/
│       ├── Sep23/
│       ├── Terrace_Nov04/
│       └── Terrace_Nov11/
├── Simulations/
│   ├── AMC1200.asy
│   ├── AMC1200.lib
│   ├── IFX_P7_600V.lib
│   └── Panel_Tester_Full_IV.asc
└── README.md
```

---

## Detailed Contents

### 1. `Readings/` — Experimental Dataset
Contains captured I-V curve datasets for two solar panels across multiple test sessions:
* **`UTL590-144GT/`**: Multi-day bench and outdoor terrace test datasets (`Sep 07`, `Sep23`, `Oct04`, `Oct23`–`Oct26`, `Oct30`–`Oct31`, `Terrace_Nov04`, `Terrace_Nov11`, `Nov17`–`Nov19`, and `Other`).
* **`Loom_Solar/`**: Test datasets for the **LoomSolar 40W** panel (`Nov16`, including reference oscilloscope waveforms in `Scope/`, and `Nov17`).

---

### 2. `Code/` — Python Scripts
Scripts for capturing, processing, plotting, and benchmarking I-V curve data:
* **`Read_IV.py`**: Captures serial data from the tester hardware and saves the I-V sweep readings to a CSV file. Run after setting the correct `COM` port, a unique output file name (do not overwrite existing files), the correct gain/scaling values, and the required plot setting (`ADC raw value` or `actual IV values`).
* **`Plot_IV.py`**: Plots the I-V curve from saved ADC CSV data using a moving average filter. Set the correct input file name (ADC CSV), the correct gain/scaling values, and the required plot setting (`ADC raw value` or `actual IV values`).
* **`Compare_Scope_ADC_Datasheet_MPP.py`**: Compares oscilloscope measurements, ADC-acquired data, panel datasheet specifications, and Maximum Power Point (MPP) values.

---

### 3. `Simulations/` — Circuit Simulations (LTspice 26.0.1.0)
Built and verified in **LTspice 26.0.1.0**:
* **`Panel_Tester_Full_IV.asc`**: Full-system schematic of the solar panel I-V curve tester.
* **`AMC1200.asy` & `AMC1200.lib`**: Custom symbol and SPICE model for the AMC1200 precision isolation amplifier.
* **`IFX_P7_600V.lib`**: SPICE model library for the Infineon 600 V P7 power MOSFET.

---

### 4. `KiCAD/` — PCB Layouts (KiCad 9.0)
Hardware PCB design archives created in **KiCad 9.0**:
1. **`PCB_3x_1_Main Circuit.zip`**: Main circuit board (switching, sensing, and control electronics).
2. **`PCB_3x_2_Cap Bank.zip`**: Capacitor bank board used as the capacitive load for sweeping the panel I-V characteristic.

---

### 5. `PPT/` — Project Presentation
Presentation slides and summary documentation for the `Panel_IV_Tester` project.

---

## Usage Workflow

1. **Circuit Simulation:** Open `Simulations/Panel_Tester_Full_IV.asc` in **LTspice 26.0.1.0** to inspect and simulate the full tester circuit.
2. **Data Acquisition:** Open `Code/Read_IV.py`, configure the `COM` port, output CSV filename, gain constants, and plot mode (`ADC raw value` or `actual IV values`), and run the script.
3. **Curve Plotting:** Open `Code/Plot_IV.py`, point it to the recorded ADC CSV file, verify the gain and plot mode settings, and generate the moving-average I-V plot.
4. **Validation & MPP Comparison:** Run `Code/Compare_Scope_ADC_Datasheet_MPP.py` to compare the ADC results against oscilloscope captures and manufacturer datasheet MPP ratings.