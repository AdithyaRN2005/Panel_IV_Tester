import pandas as pd
import matplotlib.pyplot as plt

# Option 1: Load directly from a saved CSV file
# df = pd.read_csv('Datasheet_Extract.csv', header=None, names=['x', 'y'])
df = pd.read_csv('loom_solar_40w_iv_curve.csv', header=None, names=['x', 'y'])



# Create plot
plt.figure(figsize=(8, 5))
plt.plot(df['x'], df['y'], marker='o', linestyle='-', color='#1f77b4', label='Data Line')

# Customize appearance
plt.title('CSV Data Plot', fontsize=14)
plt.xlabel('X', fontsize=12)
plt.ylabel('Y', fontsize=12)
plt.grid(True, linestyle='--', alpha=0.6)
plt.legend()
plt.tight_layout()

# Render plot
plt.show()