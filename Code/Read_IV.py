import os
import re
import time
import matplotlib.pyplot as plt
import pandas as pd
import serial

# ==========================================
# CONFIGURATION
# ==========================================
PORT = "COM4"
BAUD_RATE = 115200

# Base filepath (Extension will be appended automatically)
BASE_FILEPATH = "Nov19/Shading_05"  # Change this to your desired base filename

# Display Options
PLOT_ACTUAL_VALUES = True  # True for Volts/Amps, False for Raw ADC counts

# Hardware Calibration Parameters
ADC_BITS = 12
ADC_MAX = (1 << ADC_BITS) - 1  # 4095
V_REF = 3.3

# Voltage Channel (2.2k / 1M Divider, Gain 1)
R_TOP = 1_000_000.0
R_BOTTOM = 2_200.0
GAIN_VOLTAGE = 1.0
VOLTAGE_DIVIDER_RATIO = (R_TOP + R_BOTTOM) / R_BOTTOM

# Current Channel (3.75mΩ Shunt, Gain 8)
R_SHUNT = 0.00375
# R_SHUNT = 0.0075 ##(for 10A 75mV shunt)
GAIN_CURRENT = 8.0


# ==========================================
# HELPER FUNCTIONS
# ==========================================
def convert_adc_to_actual(df):
    """Calculates Voltage (V), Current (A), and Time (s) from raw data."""
    v_adc_voltage = (df["Raw_Voltage"] / ADC_MAX) * V_REF
    v_adc_current = (df["Raw_Current"] / ADC_MAX) * V_REF

    df["Voltage_V"] = (v_adc_voltage / GAIN_VOLTAGE) * VOLTAGE_DIVIDER_RATIO
    df["Current_A"] = v_adc_current / (R_SHUNT * GAIN_CURRENT)

    start_time_us = df["Timestamp_us"].iloc[0]
    df["Time_s"] = (df["Timestamp_us"] - start_time_us) / 1e6

    return df


def calculate_mpp(df):
    """Computes Power, identifies Maximum Power Point (MPP), and solar parameters."""
    df["Power_W"] = df["Voltage_V"] * df["Current_A"]
    
    # Find index of Maximum Power Point
    mpp_idx = df["Power_W"].idxmax()
    
    v_mpp = df.loc[mpp_idx, "Voltage_V"]
    i_mpp = df.loc[mpp_idx, "Current_A"]
    p_max = df.loc[mpp_idx, "Power_W"]
    
    # Approximate Voc and Isc from the sweep
    v_oc = df["Voltage_V"].max()
    i_sc = df["Current_A"].max()
    
    # Fill Factor (FF) percentage
    fill_factor = (p_max / (v_oc * i_sc)) * 100 if (v_oc * i_sc) > 0 else 0
    
    mpp_metrics = {
        "V_mpp": v_mpp,
        "I_mpp": i_mpp,
        "P_max": p_max,
        "V_oc": v_oc,
        "I_sc": i_sc,
        "Fill_Factor": fill_factor,
        "Index": mpp_idx
    }
    
    return df, mpp_metrics


def ensure_directory_exists(filepath):
    """Creates directory path if it does not exist."""
    folder = os.path.dirname(filepath)
    if folder:
        os.makedirs(folder, exist_ok=True)


# ==========================================
# MAIN CAPTURE FUNCTION
# ==========================================
def capture_iv_data(port, baudrate):
    print(f"Connecting to {port}...")
    try:
        ser = serial.Serial(port, baudrate, timeout=3)
        time.sleep(2)
        ser.reset_input_buffer()

        print("Sending 'ON' command to start capture...")
        ser.write(b"ON\n")

        data_rows = []
        capturing = False
        initial_temp = None

        while True:
            line = ser.readline().decode("utf-8", errors="ignore").strip()

            if not line:
                continue

            print(f"ESP32: {line}")

            if "CAPTURE_STARTED" in line:
                capturing = True
                print("Data collection in progress...")
                
                if "TEMP_C:" in line:
                    try:
                        match = re.search(r"TEMP_C:([-+]?\d*\.\d+|\d+)", line)
                        if match:
                            initial_temp = float(match.group(1))
                            print(f"Measured Initial Temp: {initial_temp} °C")
                    except ValueError:
                        pass
                continue

            if "DONE" in line:
                print("Capture complete!")
                break

            if capturing and "," in line:
                parts = line.split(",")
                if len(parts) == 4:
                    try:
                        sample_idx = int(parts[0])
                        timestamp_us = int(parts[1])
                        raw_current = int(parts[2])
                        raw_voltage = int(parts[3])

                        data_rows.append(
                            {
                                "Sample": sample_idx,
                                "Timestamp_us": timestamp_us,
                                "Raw_Current": raw_current,
                                "Raw_Voltage": raw_voltage,
                            }
                        )
                    except ValueError:
                        pass

        ser.close()

        if not data_rows:
            print("Error: No valid data points received.")
            return None, None

        df = pd.DataFrame(data_rows)
        return df, initial_temp

    except serial.SerialException as e:
        print(f"Serial Connection Error: {e}")
        return None, None


# ==========================================
# PROCESSING & PLOTTING
# ==========================================
def process_and_plot(df, initial_temp, base_filepath):
    # Convert ADC values to V, A, and calculate time
    df = convert_adc_to_actual(df)
    
    # Calculate Maximum Power Point
    df, mpp = calculate_mpp(df)

    if initial_temp is not None:
        df["Temperature_C"] = initial_temp

    total_duration_s = df["Time_s"].iloc[-1] - df["Time_s"].iloc[0]
    num_samples = len(df)
    measured_fs_hz = (num_samples - 1) / total_duration_s if total_duration_s > 0 else 0

    print(f"\n--- Performance & Timing Statistics ---")
    print(f"Total Capture Time : {total_duration_s * 1000:.2f} ms")
    print(f"Total Samples      : {num_samples}")
    print(f"Measured Sampling  : {measured_fs_hz:.2f} Hz ({measured_fs_hz / 1000:.2f} kHz)")
    if initial_temp is not None:
        print(f"Initial Temperature: {initial_temp:.2f} °C")
    print(f"---------------------------------------")
    print(f" MAXIMUM POWER POINT (MPP) RESULTS:")
    print(f" Max Power (Pmax)  : {mpp['P_max']:.3f} W")
    print(f" Voltage at MPP    : {mpp['V_mpp']:.3f} V")
    print(f" Current at MPP    : {mpp['I_mpp']:.3f} A")
    print(f" Open-Circuit (Voc): {mpp['V_oc']:.3f} V")
    print(f" Short-Circuit(Isc): {mpp['I_sc']:.3f} A")
    print(f" Fill Factor (FF)  : {mpp['Fill_Factor']:.2f}%")
    print(f"---------------------------------------\n")

    # 1. Save CSV
    csv_path = f"{base_filepath}.csv"
    ensure_directory_exists(csv_path)
    df.to_csv(csv_path, index=False)
    print(f"Data saved to {csv_path}")

    if PLOT_ACTUAL_VALUES:
        v_col, v_label, v_unit = "Voltage_V", "Voltage", "V"
        i_col, i_label, i_unit = "Current_A", "Current", "A"
    else:
        v_col, v_label, v_unit = "Raw_Voltage", "Raw Voltage", "ADC"
        i_col, i_label, i_unit = "Raw_Current", "Raw Current", "ADC"

    # Create 3 Subplots (Time series, I-V Curve, P-V Curve)
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    ax_ts, ax_iv, ax_pv = axes

    # Subplot 1: Time Series
    ax_ts.set_xlabel("Time (s)")
    ax_ts.set_ylabel(f"{i_label} ({i_unit})", color="tab:blue")
    ax_ts.plot(df["Time_s"], df[i_col], color="tab:blue", label=i_label, linewidth=1.2)
    ax_ts.tick_params(axis="y", labelcolor="tab:blue")

    ax_ts_v = ax_ts.twinx()
    ax_ts_v.set_ylabel(f"{v_label} ({v_unit})", color="tab:orange")
    ax_ts_v.plot(df["Time_s"], df[v_col], color="tab:orange", label=v_label, linewidth=1.2)
    ax_ts_v.tick_params(axis="y", labelcolor="tab:orange")
    ax_ts.set_title("Current & Voltage vs. Time")
    ax_ts.grid(True, linestyle="--", alpha=0.6)

    # Subplot 2: Solar I-V Curve with MPP Marker
    temp_title_str = f" @ {initial_temp:.1f}°C" if initial_temp is not None else ""
    ax_iv.plot(df[v_col], df[i_col], color="purple", linestyle="-", label="I-V Curve")
    ax_iv.scatter([mpp["V_mpp"]], [mpp["I_mpp"]], color="red", s=80, zorder=5, label=f"MPP ({mpp['P_max']:.2f}W)")
    ax_iv.set_title(f"Solar I-V Curve{temp_title_str}")
    ax_iv.set_xlabel(f"{v_label} ({v_unit})")
    ax_iv.set_ylabel(f"{i_label} ({i_unit})")
    ax_iv.legend(loc="lower left")
    ax_iv.grid(True, linestyle="--", alpha=0.6)

    # Subplot 3: P-V (Power-Voltage) Curve
    ax_pv.plot(df[v_col], df["Power_W"], color="green", linestyle="-", label="Power Curve")
    ax_pv.scatter([mpp["V_mpp"]], [mpp["P_max"]], color="red", s=80, zorder=5, label=f"Pmax = {mpp['P_max']:.2f}W")
    ax_pv.set_title("Power vs. Voltage (P-V)")
    ax_pv.set_xlabel(f"{v_label} ({v_unit})")
    ax_pv.set_ylabel("Power (W)")
    ax_pv.legend(loc="lower left")
    ax_pv.grid(True, linestyle="--", alpha=0.6)

    # Set overall title with Temperature if available
    if initial_temp is not None:
        fig.suptitle(f"Solar IV Measurement — Temperature: {initial_temp:.1f} °C", fontsize=14, fontweight='bold')
        fig.tight_layout(rect=[0, 0, 1, 0.95])  # Adjust top layout so suptitle doesn't overlap
    else:
        fig.tight_layout()

    # 2. Save PNG
    png_path = f"{base_filepath}.png"
    fig.savefig(png_path, dpi=300)
    print(f"Plot saved to {png_path}")

    plt.show()


# ==========================================
# EXECUTION ENTRY POINT
# ==========================================
if __name__ == "__main__":
    df, initial_temp = capture_iv_data(PORT, BAUD_RATE)

    if df is not None:
        process_and_plot(df, initial_temp, BASE_FILEPATH)