import os
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ==========================================
# CONFIGURATION & FILEPATHS
# ==========================================
DATA_DIR = r"D:\ACADEMICS\SEMESTER 7\PANEL IV TESTER\Dataset\Loom_Solar"  # Update this path to your dataset directory

ADC_FILE = os.path.join(DATA_DIR, "Nov16/NP_02.csv")
SCOPE_V_FILE = os.path.join(DATA_DIR, "Nov16/Scope/NP_C2_02.csv")  # C1 = Voltage
SCOPE_I_FILE = os.path.join(DATA_DIR, "Nov16/Scope/NP_C1_02.csv")  # C2 = Current
DATASHEET_FILE = os.path.join(DATA_DIR, "loom_solar_40w_iv_curve.csv")

OUTPUT_PLOT = os.path.join(DATA_DIR, "Comparison_nov16_02.png")

# ==========================================
# ENVIRONMENTAL & PANEL STC PARAMETERS
# ==========================================
G_STC = 1000.0       # W/m^2
T_STC = 25.0         # °C
NOCT = 45.0          # Nominal Operating Cell Temp (°C)

# Measured Test Conditions
G_MEASURED = 500.0   # Measured Irradiance (W/m^2)
T_AMB = 30.0         # Ambient Temperature (°C)
WIND_SPEED = 1.0     # Wind speed (m/s) (currently unused)

# Cell Temperature Override
T_CELL_MEASURED = None  # Measured Cell Temperature (°C); set None to estimate from NOCT

# Temperature Coefficients
ALPHA_I = 0.0005     # Current temp coefficient (+0.05%/°C)
BETA_V = -0.0030     # Voltage temp coefficient (-0.30%/°C)
R_SERIES = 0.35      # Series resistance estimation (Ohms)

N_CELLS = 60
VT = 0.026 * N_CELLS

# Axis limits
V_MIN, V_MAX, V_STEP = 0.0, 25.0, 5.0
I_MIN, I_MAX, I_STEP = 0.0, 3.0, 0.5

# Hardware ADC Calibration Constants
ADC_BITS = 12
ADC_MAX = (1 << ADC_BITS) - 1
V_REF = 3.3

R_TOP = 1_000_000.0
R_BOTTOM = 2_200.0
GAIN_VOLTAGE = 1.0
VOLTAGE_DIVIDER_RATIO = (R_TOP + R_BOTTOM) / R_BOTTOM

R_SHUNT = 0.0075
GAIN_CURRENT = 8.0

SCOPE_V_SCALE = 1.0
SCOPE_I_SCALE = 1.0

# Moving Average Window Sizes
MA_WINDOW_ADC = 25
MA_WINDOW_SCOPE = 50

# ==========================================
# INITIAL SPIKE REMOVAL SETTINGS  (NEW)
# ==========================================
REMOVE_INITIAL_SPIKE = True
SPIKE_SEARCH_FRAC = 0.30     # spike must lie in the first 30% of the sweep
SPIKE_TOLERANCE = 0.03       # spike is over once current is within 3% of the Isc plateau
SPIKE_REF_V_BAND = (0.05, 0.20)  # plateau reference taken where V is 5-20% of Voc
SPIKE_MARGIN_SAMPLES = 5     # extra samples dropped after the spike ends (ringing)
SPIKE_CUT_TIME_S = None      # manual override, e.g. 0.0008 (seconds). None = auto-detect


# ==========================================
# HELPER FUNCTIONS
# ==========================================
def load_scope_csv(filepath):
    """Loads oscilloscope CSV skipping metadata header."""
    skip_rows = 0
    with open(filepath, "r") as f:
        for i, line in enumerate(f):
            if "Second" in line or "Value" in line:
                skip_rows = i + 1
                break

    df = pd.read_csv(filepath, skiprows=skip_rows, names=["Second", "Value"], usecols=[0, 1])
    df["Second"] = pd.to_numeric(df["Second"], errors="coerce")
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    df.dropna(inplace=True)
    df.reset_index(drop=True, inplace=True)  # FIX: keep positional == label index
    return df


def process_adc_data(filepath):
    """Loads and converts ESP32 ADC data."""
    df = pd.read_csv(filepath)

    v_adc_v = (df["Raw_Voltage"] / ADC_MAX) * V_REF
    v_adc_i = (df["Raw_Current"] / ADC_MAX) * V_REF

    df["Voltage_V"] = (v_adc_v / GAIN_VOLTAGE) * VOLTAGE_DIVIDER_RATIO
    df["Current_A"] = v_adc_i / (R_SHUNT * GAIN_CURRENT)

    if "Timestamp_us" in df.columns:
        df["Time_s"] = (df["Timestamp_us"] - df["Timestamp_us"].iloc[0]) / 1e6
    else:
        df["Time_s"] = df["Sample"] / 33500.0

    return df


def load_datasheet_csv(filepath):
    """Loads reference datasheet curve CSV (x=Voltage, y=Current)."""
    df = pd.read_csv(filepath, header=None, names=["Voltage_V", "Current_A"])
    df["Voltage_V"] = pd.to_numeric(df["Voltage_V"], errors="coerce")
    df["Current_A"] = pd.to_numeric(df["Current_A"], errors="coerce")
    df.dropna(inplace=True)
    return df


def scale_iv_curve(df_stc, g_meas, t_amb, noct, t_cell_override=None):
    """Scales STC datasheet I-V curve to measured conditions (simplified IEC 60891-style)."""
    if t_cell_override is not None:
        t_cell = t_cell_override
    else:
        t_cell = t_amb + ((noct - 20.0) / 800.0) * g_meas

    delta_t = t_cell - T_STC
    g_ratio = g_meas / G_STC

    df_scaled = pd.DataFrame()
    df_scaled["Current_A"] = df_stc["Current_A"] * g_ratio * (1.0 + ALPHA_I * delta_t)

    delta_i = df_scaled["Current_A"] - df_stc["Current_A"]
    log_g_ratio = np.log(g_ratio) if g_ratio > 0 else 0.0

    df_scaled["Voltage_V"] = (
        df_stc["Voltage_V"]
        + (df_stc["Voltage_V"] * BETA_V * delta_t)
        + (VT * log_g_ratio)
        - (R_SERIES * delta_i)
    )

    df_scaled["Current_A"] = df_scaled["Current_A"].clip(lower=0.0)
    df_scaled["Voltage_V"] = df_scaled["Voltage_V"].clip(lower=0.0)
    return df_scaled


def find_spike_end_idx(v, i, smooth_win):
    """
    Returns the index at which the initial inrush current spike has ended
    (0 if no spike is found). Samples [0:idx] are the spike + its rise.

    Logic:
      1. Find the current peak in the first SPIKE_SEARCH_FRAC of the data.
      2. Estimate the true Isc plateau = median current where V is 5-20% of Voc.
      3. If the peak isn't meaningfully above that plateau -> no spike.
      4. Otherwise the spike ends at the first sample after the peak where the
         current has fallen back to within SPIKE_TOLERANCE of the plateau.
    """
    v = np.asarray(v, dtype=float)
    i = np.asarray(i, dtype=float)
    i_s = pd.Series(i).rolling(smooth_win, min_periods=1, center=True).mean().to_numpy()
    v_s = pd.Series(v).rolling(smooth_win, min_periods=1, center=True).mean().to_numpy()

    n = len(i_s)
    n_search = max(int(n * SPIKE_SEARCH_FRAC), 2)
    peak = int(np.argmax(i_s[:n_search]))

    v_oc = np.max(v_s)
    lo, hi = SPIKE_REF_V_BAND
    band = (v_s >= lo * v_oc) & (v_s <= hi * v_oc)
    band[: peak + 1] = False

    if band.sum() >= 5:
        i_ref = np.median(i_s[band])
    else:
        i_ref = np.median(i_s[peak:n_search])

    if i_s[peak] <= i_ref * (1.0 + SPIKE_TOLERANCE):
        return 0  # no real spike

    after = np.where(i_s[peak:] <= i_ref * (1.0 + SPIKE_TOLERANCE))[0]
    end = peak + int(after[0]) if after.size else peak
    return min(end + SPIKE_MARGIN_SAMPLES, n - 1)


def calculate_mpp(voltage, current):
    """Computes Power and extracts Maximum Power Point (MPP) metrics."""
    voltage = np.asarray(voltage, dtype=float)
    current = np.asarray(current, dtype=float)
    power = voltage * current

    if len(power) == 0:
        return {"P_max": 0, "V_mpp": 0, "I_mpp": 0, "V_oc": 0, "I_sc": 0, "Fill_Factor": 0}

    max_idx = np.argmax(power)
    p_max = power[max_idx]
    v_mpp = voltage[max_idx]
    i_mpp = current[max_idx]

    # Voc = highest voltage; Isc = median current near the lowest voltage
    # (FIX: np.max(current) would pick up noise/spikes instead of true Isc)
    v_oc = np.max(voltage)
    v_span = v_oc - np.min(voltage)
    near_zero_v = voltage <= np.min(voltage) + 0.03 * v_span
    i_sc = np.median(current[near_zero_v])

    fill_factor = (p_max / (v_oc * i_sc)) * 100 if (v_oc * i_sc) > 0 else 0

    return {
        "P_max": p_max,
        "V_mpp": v_mpp,
        "I_mpp": i_mpp,
        "V_oc": v_oc,
        "I_sc": i_sc,
        "Fill_Factor": fill_factor,
    }


# ==========================================
# MAIN EXECUTION
# ==========================================
def main():
    print("Loading ADC dataset...")
    df_adc = process_adc_data(ADC_FILE)

    print("Loading Oscilloscope datasets...")
    df_v = load_scope_csv(SCOPE_V_FILE)
    df_i = load_scope_csv(SCOPE_I_FILE)

    print("Loading Datasheet STC curve...")
    df_stc = load_datasheet_csv(DATASHEET_FILE)

    print("Scaling Datasheet curve to measured environmental conditions...")
    df_datasheet_scaled = scale_iv_curve(
        df_stc, G_MEASURED, T_AMB, NOCT, T_CELL_MEASURED
    )

    # 1. Scope Time Alignment
    i_vals = df_i["Value"].to_numpy()
    i_threshold = i_vals.max() * 0.1
    above = i_vals > i_threshold
    trigger_idx = int(np.argmax(above)) if above.any() else 0  # FIX: positional index
    t_zero = df_i["Second"].iloc[trigger_idx]

    df_v["Time_s"] = df_v["Second"] - t_zero
    df_i["Time_s"] = df_i["Second"] - t_zero

    # 2. Scope Value Scaling
    df_v["Voltage_V"] = df_v["Value"] * SCOPE_V_SCALE
    df_i["Current_A"] = df_i["Value"] * SCOPE_I_SCALE

    # ==========================================
    # 3. SWEEP TRIMMING & DATA ALIGNMENT
    # ==========================================
    SWEEP_END_TIME_S = 0.035

    df_adc = df_adc[df_adc["Time_s"] <= SWEEP_END_TIME_S].copy()
    df_i = df_i[df_i["Time_s"] <= SWEEP_END_TIME_S].copy()

    min_valid_time = max(df_adc["Time_s"].min(), df_i["Time_s"].min())
    max_time_s = min(df_adc["Time_s"].max(), df_i["Time_s"].max())

    df_v = df_v[(df_v["Time_s"] >= min_valid_time) & (df_v["Time_s"] <= max_time_s)].copy()
    df_i = df_i[(df_i["Time_s"] >= min_valid_time) & (df_i["Time_s"] <= max_time_s)].copy()
    df_adc_trimmed = df_adc[(df_adc["Time_s"] >= min_valid_time) & (df_adc["Time_s"] <= max_time_s)].copy()
    df_adc_trimmed.reset_index(drop=True, inplace=True)

    # FIX: interpolate scope onto the ACTUAL ADC timestamps (not a uniform linspace),
    # so ADC and scope samples are compared at identical times.
    t_adc = df_adc_trimmed["Time_s"].to_numpy()
    scope_v_interp = np.interp(t_adc, df_v["Time_s"], df_v["Voltage_V"])
    scope_i_interp = np.interp(t_adc, df_i["Time_s"], df_i["Current_A"])

    # ==========================================
    # 3b. INITIAL CURRENT SPIKE REMOVAL (NEW)
    # Removes the inrush spike AND the voltage samples recorded at the same
    # instants, from every dataset. Source CSV files are never modified.
    # ==========================================
    if REMOVE_INITIAL_SPIKE:
        if SPIKE_CUT_TIME_S is not None:
            t_cut = SPIKE_CUT_TIME_S
        else:
            end_adc = find_spike_end_idx(
                df_adc_trimmed["Voltage_V"], df_adc_trimmed["Current_A"], MA_WINDOW_ADC
            )
            end_scope = find_spike_end_idx(scope_v_interp, scope_i_interp, MA_WINDOW_ADC)
            # Use one common cut time so ADC and scope stay aligned
            t_cut = max(t_adc[end_adc], t_adc[end_scope])

        print(f"Initial spike removed: cutting all data before t = {t_cut * 1e3:.3f} ms")

        keep = t_adc >= t_cut
        df_adc_trimmed = df_adc_trimmed[keep].reset_index(drop=True)
        scope_v_interp = scope_v_interp[keep]
        scope_i_interp = scope_i_interp[keep]
        df_v = df_v[df_v["Time_s"] >= t_cut].copy()
        df_i = df_i[df_i["Time_s"] >= t_cut].copy()

    # 4. Moving Averages (applied AFTER the cut so the spike can't leak in)
    df_adc_trimmed["Current_A_MA"] = (
        df_adc_trimmed["Current_A"].rolling(window=MA_WINDOW_ADC, min_periods=1, center=True).mean()
    )
    df_adc_trimmed["Voltage_V_MA"] = (
        df_adc_trimmed["Voltage_V"].rolling(window=MA_WINDOW_ADC, min_periods=1, center=True).mean()
    )

    scope_i_ma = (
        pd.Series(scope_i_interp).rolling(window=MA_WINDOW_SCOPE, min_periods=1, center=True).mean().to_numpy()
    )
    scope_v_ma = (
        pd.Series(scope_v_interp).rolling(window=MA_WINDOW_SCOPE, min_periods=1, center=True).mean().to_numpy()
    )

    # ==========================================
    # MPP CALCULATIONS ACROSS ALL DATASETS
    # ==========================================
    mpp_adc = calculate_mpp(df_adc_trimmed["Voltage_V_MA"], df_adc_trimmed["Current_A_MA"])
    mpp_scope = calculate_mpp(scope_v_ma, scope_i_ma)
    mpp_scaled = calculate_mpp(df_datasheet_scaled["Voltage_V"], df_datasheet_scaled["Current_A"])
    mpp_stc = calculate_mpp(df_stc["Voltage_V"], df_stc["Current_A"])

    print("\n" + "=" * 80)
    print("                 MAXIMUM POWER POINT (MPP) COMPARISON SUMMARY")
    print("=" * 80)
    print(f"{'Dataset':<25} | {'Pmax (W)':<9} | {'Vmpp (V)':<9} | {'Impp (A)':<9} | {'Voc (V)':<8} | {'Isc (A)':<8} | {'FF (%)':<6}")
    print("-" * 80)
    for name, m in [
        ("ESP32 ADC (Smoothed)", mpp_adc),
        ("Oscilloscope (Smoothed)", mpp_scope),
        ("Scaled Datasheet", mpp_scaled),
        ("Raw STC Datasheet", mpp_stc),
    ]:
        print(f"{name:<25} | {m['P_max']:<9.2f} | {m['V_mpp']:<9.2f} | {m['I_mpp']:<9.2f} | "
              f"{m['V_oc']:<8.2f} | {m['I_sc']:<8.2f} | {m['Fill_Factor']:<6.1f}")
    print("=" * 80 + "\n")

    # ==========================================
    # PLOTTING
    # ==========================================
    fig, (ax_ts, ax_iv) = plt.subplots(1, 2, figsize=(16, 6))

    # --- Subplot 1: Time-Series Overlay ---
    ax_ts.plot(df_adc_trimmed["Time_s"], df_adc_trimmed["Current_A"], color="navy", alpha=0.2, linewidth=0.8)
    ax_ts.plot(df_i["Time_s"], df_i["Current_A"], color="cyan", alpha=0.2, linewidth=0.8)

    ax_ts.plot(
        df_adc_trimmed["Time_s"],
        df_adc_trimmed["Current_A_MA"],
        label=f"ADC Current (MA {MA_WINDOW_ADC})",
        color="navy",
        linewidth=1.8,
    )
    ax_ts.plot(
        df_i["Time_s"],
        df_i["Current_A"].rolling(window=MA_WINDOW_SCOPE, min_periods=1, center=True).mean(),
        label=f"Scope Current (MA {MA_WINDOW_SCOPE}) [C2]",
        color="cyan",
        linestyle="--",
        linewidth=1.5,
    )
    ax_ts.set_xlabel("Time (s)")
    ax_ts.set_ylabel("Current (A)", color="navy")
    ax_ts.tick_params(axis="y", labelcolor="navy")

    ax_ts_v = ax_ts.twinx()
    ax_ts_v.plot(df_adc_trimmed["Time_s"], df_adc_trimmed["Voltage_V"], color="darkred", alpha=0.2, linewidth=0.8)
    ax_ts_v.plot(df_v["Time_s"], df_v["Voltage_V"], color="orange", alpha=0.2, linewidth=0.8)

    ax_ts_v.plot(
        df_adc_trimmed["Time_s"],
        df_adc_trimmed["Voltage_V_MA"],
        label=f"ADC Voltage (MA {MA_WINDOW_ADC})",
        color="darkred",
        linewidth=1.8,
    )
    ax_ts_v.plot(
        df_v["Time_s"],
        df_v["Voltage_V"].rolling(window=MA_WINDOW_SCOPE, min_periods=1, center=True).mean(),
        label=f"Scope Voltage (MA {MA_WINDOW_SCOPE}) [C1]",
        color="orange",
        linestyle="--",
        linewidth=1.5,
    )
    ax_ts_v.set_ylabel("Voltage (V)", color="darkred")
    ax_ts_v.tick_params(axis="y", labelcolor="darkred")

    ax_ts.set_title("Time-Series Overlay: ADC vs. Oscilloscope (Spike Removed, Smoothed)")
    ax_ts.grid(True, linestyle="--", alpha=0.5)

    lines_1, labels_1 = ax_ts.get_legend_handles_labels()
    lines_2, labels_2 = ax_ts_v.get_legend_handles_labels()
    ax_ts.legend(lines_1 + lines_2, labels_1 + labels_2, loc="center right")

    # --- Subplot 2: Clean I-V Curve Overlay & MPP Markers ---
    ax_iv.plot(df_adc_trimmed["Voltage_V"], df_adc_trimmed["Current_A"], color="purple", alpha=0.25, linewidth=1)
    ax_iv.plot(scope_v_interp, scope_i_interp, color="green", alpha=0.25, linewidth=1)

    ax_iv.plot(
        df_stc["Voltage_V"],
        df_stc["Current_A"],
        label="Datasheet Curve (STC: 1000 W/m²)",
        color="gray",
        linestyle=":",
        linewidth=1.5,
    )

    ax_iv.plot(
        df_datasheet_scaled["Voltage_V"],
        df_datasheet_scaled["Current_A"],
        label=f"Datasheet Scaled ({G_MEASURED:.0f} W/m²)",
        color="#1f77b4",
        linestyle="-",
        linewidth=1.8,
    )
    ax_iv.scatter([mpp_scaled["V_mpp"]], [mpp_scaled["I_mpp"]], color="#1f77b4", s=70, zorder=5, marker="^")

    ax_iv.plot(
        df_adc_trimmed["Voltage_V_MA"],
        df_adc_trimmed["Current_A_MA"],
        label="ADC Curve (Smoothed)",
        color="purple",
        linewidth=2.0,
    )
    ax_iv.scatter([mpp_adc["V_mpp"]], [mpp_adc["I_mpp"]], color="purple", s=70, zorder=5, marker="o")

    ax_iv.plot(
        scope_v_ma,
        scope_i_ma,
        label="Scope Reference (Smoothed)",
        color="green",
        linestyle="--",
        linewidth=1.8,
    )
    ax_iv.scatter([mpp_scope["V_mpp"]], [mpp_scope["I_mpp"]], color="green", s=70, zorder=5, marker="s")

    ax_iv.set_xlim(V_MIN, V_MAX)
    ax_iv.set_ylim(I_MIN, I_MAX)
    ax_iv.set_xticks(np.arange(V_MIN, V_MAX + (V_STEP / 2.0), V_STEP))
    ax_iv.set_yticks(np.arange(I_MIN, I_MAX + (I_STEP / 2.0), I_STEP))

    ax_iv.set_title("I-V Curve & MPP Comparison (Initial Spike Removed)")
    ax_iv.set_xlabel("Voltage (V)")
    ax_iv.set_ylabel("Current (A)")
    ax_iv.grid(True, linestyle="--", alpha=0.5)
    ax_iv.legend(loc="lower left", fontsize=9)

    fig.tight_layout()
    fig.savefig(OUTPUT_PLOT, dpi=300)
    print(f"Comparison plot saved successfully to: {OUTPUT_PLOT}")
    plt.show()


if __name__ == "__main__":
    main()