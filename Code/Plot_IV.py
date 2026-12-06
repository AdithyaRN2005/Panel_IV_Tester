import pandas as pd
import matplotlib.pyplot as plt

# ============================================================
# SETTINGS
# ============================================================
CSV_FILE = "../Loom_Solar/Nov17/NP_02.csv"

PLOT_RAW_ADC = False        # True = display raw ADC counts, False = display scaled Volts & Amps

ZOOM_ENABLED = False       # True = zoom, False = plot entire data
ZOOM_START = 0
ZOOM_END = 400

SHOW_INDEX = False         # True = show sample index on I-V curve

# --- MOVING AVERAGE SETTINGS ---
MA_ENABLED = True          # True = apply moving average, False = use unfiltered data
MA_WINDOW = 10             # Number of samples in the moving average window
PLOT_UNFILTERED_BG = True  # Show faint unfiltered signal behind the moving average

# --- 12-BIT ADC SETTINGS (Used when PLOT_RAW_ADC = False) ---
ADC_BITS = 12              # 12-bit resolution (0 to 4095)
V_REF = 3.3                # Reference voltage (3.3 V)
ADC_COUNTS_TO_VOLTS = V_REF / (2**ADC_BITS - 1)  # 3.3 / 4095 ≈ 0.00080586 V/count

# --- HARDWARE FRONT-END PARAMETERS (Used when PLOT_RAW_ADC = False) ---
# 1. Voltage Divider + AMC Stage
R_TOP = 1e6                # 1 MOhm
R_BOTTOM = 2.2e3           # 2.2 kOhm
V_AMC_GAIN = 1           # Adjustable gain of Voltage AMC amplifier
V_OFFSET_COUNTS = 0.0      # Zero-offset in raw ADC counts (e.g., 2048 if centered at Vref/2)

# 2. Current Shunt (FL20) + AMC Stage
R_SHUNT = 3.75e-3  * 2        # 3.75 mOhm
I_AMC_GAIN = 8           # Adjustable gain of Current AMC amplifier
I_OFFSET_COUNTS = 0.0      # Zero-offset in raw ADC counts (e.g., 2048 if bidirectional)


# ============================================================
# CALCULATE NET SCALING FACTORS
# ============================================================
DIVIDER_RATIO = R_BOTTOM / (R_TOP + R_BOTTOM)
TOTAL_V_GAIN = DIVIDER_RATIO * V_AMC_GAIN
TOTAL_I_GAIN = R_SHUNT * I_AMC_GAIN


# ============================================================
# READ, SCALE (OPTIONAL) & FILTER DATA
# ============================================================
df = pd.read_csv(CSV_FILE)

# 1. Select Raw ADC counts or Scaled Physical units
if PLOT_RAW_ADC:
    df["Base_Voltage"] = df["Raw_Voltage"]
    df["Base_Current"] = df["Raw_Current"]
    v_unit = "Raw ADC Counts"
    i_unit = "Raw ADC Counts"
    mode_tag = "Raw 12-bit ADC"
else:
    v_adc = (df["Raw_Voltage"] - V_OFFSET_COUNTS) * ADC_COUNTS_TO_VOLTS
    i_adc = (df["Raw_Current"] - I_OFFSET_COUNTS) * ADC_COUNTS_TO_VOLTS
    df["Base_Voltage"] = v_adc / TOTAL_V_GAIN
    df["Base_Current"] = i_adc / TOTAL_I_GAIN
    v_unit = "Actual Voltage (V)"
    i_unit = "Actual Current (A)"
    mode_tag = f"V_AMC: {V_AMC_GAIN}x, I_AMC: {I_AMC_GAIN}x"

# 2. Apply Moving Average Filter
if MA_ENABLED and MA_WINDOW > 1:
    df["Plot_Voltage"] = df["Base_Voltage"].rolling(window=MA_WINDOW, min_periods=1, center=True).mean()
    df["Plot_Current"] = df["Base_Current"].rolling(window=MA_WINDOW, min_periods=1, center=True).mean()
else:
    df["Plot_Voltage"] = df["Base_Voltage"]
    df["Plot_Current"] = df["Base_Current"]

# 3. Apply Zoom
if ZOOM_ENABLED:
    plot_df = df[
        (df["Sample"] >= ZOOM_START) &
        (df["Sample"] <= ZOOM_END)
    ].copy()
else:
    plot_df = df.copy()


# ============================================================
# VOLTAGE vs SAMPLE
# ============================================================
plt.figure(figsize=(10, 5))

if MA_ENABLED and PLOT_UNFILTERED_BG:
    plt.plot(
        plot_df["Sample"],
        plot_df["Base_Voltage"],
        color="steelblue",
        alpha=0.25,
        label="Unfiltered"
    )

plt.plot(
    plot_df["Sample"],
    plot_df["Plot_Voltage"],
    marker="o",
    markersize=4,
    color="steelblue",
    label=f"Voltage"
)

plt.xlabel("Sample / Time Index")
plt.ylabel(v_unit)
plt.title(f"Voltage vs Sample")
plt.legend()
plt.grid(True)
plt.tight_layout()


# ============================================================
# CURRENT vs SAMPLE
# ============================================================
plt.figure(figsize=(10, 5))

if MA_ENABLED and PLOT_UNFILTERED_BG:
    plt.plot(
        plot_df["Sample"],
        plot_df["Base_Current"],
        color="darkorange",
        alpha=0.25,
        label="Unfiltered"
    )

plt.plot(
    plot_df["Sample"],
    plot_df["Plot_Current"],
    marker="o",
    markersize=4,
    color="darkorange",
    label=f"Current"
)

plt.xlabel("Sample / Time Index")
plt.ylabel(i_unit)
plt.title(f"Current vs Sample)")
plt.legend()
plt.grid(True)
plt.tight_layout()


# ============================================================
# I-V CURVE
# ============================================================
plt.figure(figsize=(10, 5))

plt.plot(
    plot_df["Plot_Voltage"],
    plot_df["Plot_Current"],
    marker="o",
    markersize=4,
    color="green"
)

# Show sample index only if enabled
if SHOW_INDEX:
    for _, row in plot_df.iterrows():
        plt.annotate(
            int(row["Sample"]),
            (row["Plot_Voltage"], row["Plot_Current"]),
            xytext=(5, 5),
            textcoords="offset points"
        )

plt.xlabel(v_unit)
plt.ylabel(i_unit)
plt.title(f"I-V Curve")
plt.grid(True)
plt.tight_layout()

plt.show()