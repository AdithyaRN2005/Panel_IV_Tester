import numpy as np

# Load calibrated data
data = np.loadtxt("14_11_2.txt")
wavelengths = data[:, 0]       # nm
spectral_irrad = data[:, 1]    # uW / cm^2 / nm

# Trapezoidal integration across wavelengths
total_irrad_uW_cm2 = np.trapz(spectral_irrad, wavelengths)

# Unit conversions
total_irrad_W_m2 = total_irrad_uW_cm2 / 100.0   # Convert to W/m^2
total_suns = total_irrad_W_m2 / 1000.0          # Convert to Suns (1 Sun = 1000 W/m^2)

print(f"Raw Integrated Value:  {total_irrad_uW_cm2:.2f} uW/cm^2")
print(f"Total Irradiance:    {total_irrad_W_m2:.2f} W/m^2")
print(f"Equivalent Suns:     {total_suns:.4f} Suns")