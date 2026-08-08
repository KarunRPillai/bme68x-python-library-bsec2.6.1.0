#!/usr/bin/env python3
"""
============================================================
 BME688 Gas Sensor – Radxa Cubie A7Z (Linux aarch64)
 I2C Bus    : /dev/i2c-2  (Radxa default)
 I2C Address: 0x76 (SDO LOW)
 Features   : Multi-heater profile, BSEC2 IAQ, CO2 equiv,
              bVOC, Gas classification, IAQ classification
 Library    : bme68x Python wrapper (BSEC2 v2.6.1.0)
============================================================

 INSTALL:
   See README.md for full setup instructions.
   Quick start:
     source ~/bsec_env/bin/activate
     python3 bme688_bsec2.py

 WIRING:
   VIN → Pin 1 (3.3V)
   GND → Pin 6
   SDA → Pin 3
   SCL → Pin 5
   SDO → GND  (sets address 0x76)
============================================================
"""

import time
import math
import sys
from datetime import datetime

# ─────────────────────────────────────────────
#  IMPORTS
# ─────────────────────────────────────────────
try:
    from bme68x import BME68X
    import bme68xConstants as cst
    import bsecConstants as bsec
except ImportError:
    print("[ERROR] bme68x module not found.")
    print("        Activate your venv first:")
    print("          source ~/bsec_env/bin/activate")
    print("        Then reinstall:")
    print("          cd ~/bsec_env/bme68x-python-library-bsec2.6.1.0")
    print("          BSEC2=64 python3 setup.py install")
    sys.exit(1)

# ─────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────
I2C_BUS         = 2        # /dev/i2c-2 (Radxa Cubie A7Z default)
I2C_ADDR        = 0x76     # SDO → GND = 0x76 | SDO → 3.3V = 0x77
POLL_INTERVAL   = 3.0      # seconds between readings (LP mode = 3s)
PRINT_DIVIDER   = "─" * 50

# ─────────────────────────────────────────────
#  MULTI-HEATER PROFILE  (10 steps)
#  Mirrors the Arduino heaterTemp / heaterDuration arrays.
#  Low  temp → VOC / alcohol detection
#  Mid  temp → CO / methane range
#  High temp → H2S / ammonia / NOx oxidation
# ─────────────────────────────────────────────
HEATER_STEPS = 10

HEATER_TEMP = [
    200, 240, 280, 320, 360,   # Ramp up
    360, 320, 280, 240, 200    # Cool down (symmetric sweep)
]

HEATER_DURATION = [
    100, 100, 100, 100, 150,   # Extra time at peak
    150, 100, 100, 100, 100    # Cool down
]

# ─────────────────────────────────────────────
#  IAQ CLASSIFICATION
#  Bosch IAQ scale 0–500
# ─────────────────────────────────────────────
def classify_iaq(iaq):
    if iaq is None or math.isnan(iaq):
        return "Unknown"
    if   iaq <= 50:   return "EXCELLENT       (pure air)"
    elif iaq <= 100:  return "GOOD            (no irritation)"
    elif iaq <= 150:  return "LIGHTLY POLLUTED"
    elif iaq <= 200:  return "MODERATELY POLLUTED"
    elif iaq <= 250:  return "HEAVILY POLLUTED"
    elif iaq <= 350:  return "SEVERELY POLLUTED"
    else:             return "EXTREMELY POLLUTED"

# ─────────────────────────────────────────────
#  GAS CLASS DETECTION
#  Heuristic using bVOC + CO2 equivalent
# ─────────────────────────────────────────────
def classify_gas(gas_percent, bvoc, co2_eq):
    if bvoc is None or co2_eq is None:
        return "Sensor warming up..."
    try:
        bvoc   = float(bvoc)
        co2_eq = float(co2_eq)
    except (TypeError, ValueError):
        return "Sensor warming up..."

    if bvoc > 1.5 and co2_eq < 1500:
        return "ALCOHOL / H2 detected       (high VOC)"
    elif co2_eq > 2000 and bvoc < 0.5:
        return "COMBUSTION / CO2 spike      (poor ventilation)"
    elif bvoc > 0.5 and co2_eq > 1000:
        return "MIXED VOC + CO2             (solvent / paint fumes)"
    elif 1000 < co2_eq <= 2000:
        return "ELEVATED CO2                (occupancy / poor ventilation)"
    else:
        return "CLEAN AIR                   (within baseline)"

# ─────────────────────────────────────────────
#  PRETTY PRINT DATA
# ─────────────────────────────────────────────
def print_data(data, step_index=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    iaq         = data.get('iaq')
    iaq_acc     = data.get('iaq_accuracy', 0)
    static_iaq  = data.get('static_iaq')
    co2_eq      = data.get('co2_equivalent')
    bvoc        = data.get('breath_voc_equivalent')
    temp        = data.get('temperature')       or data.get('raw_temperature')
    humidity    = data.get('humidity')          or data.get('raw_humidity')
    pressure    = data.get('raw_pressure')
    raw_gas     = data.get('raw_gas')
    gas_pct     = data.get('gas_percentage')
    stab        = data.get('stabilization_status')
    run_in      = data.get('run_in_status')

    # Convert pressure Pa → hPa if needed
    if pressure and pressure > 10000:
        pressure = pressure / 100.0

    print(f"\n┌{PRINT_DIVIDER}┐")
    print(f"│  Timestamp     : {now}")
    if step_index is not None:
        print(f"│  Heater Step   : {step_index + 1} / {HEATER_STEPS}")
    print(f"├── Environment {'─'*37}┤")
    print(f"│  Temperature   : {temp:.2f} °C"      if temp     is not None else "│  Temperature   : --")
    print(f"│  Humidity      : {humidity:.2f} %rH" if humidity is not None else "│  Humidity      : --")
    print(f"│  Pressure      : {pressure:.2f} hPa" if pressure is not None else "│  Pressure      : --")
    print(f"├── Gas Resistance {'─'*33}┤")
    print(f"│  Raw Resistance: {raw_gas:.0f} Ω"    if raw_gas  is not None else "│  Raw Resistance: --")
    print(f"│  Gas %         : {gas_pct:.1f} %"    if gas_pct  is not None else "│  Gas %         : --")
    print(f"├── Air Quality {'─'*36}┤")
    print(f"│  IAQ           : {iaq:.1f}  (accuracy {iaq_acc}/3)" if iaq is not None else "│  IAQ           : --")
    print(f"│  Static IAQ    : {static_iaq:.1f}"   if static_iaq is not None else "│  Static IAQ    : --")
    print(f"│  CO2 equiv.    : {co2_eq:.1f} ppm"   if co2_eq   is not None else "│  CO2 equiv.    : --")
    print(f"│  bVOC equiv.   : {bvoc:.2f} ppm"     if bvoc     is not None else "│  bVOC equiv.   : --")
    stab_str   = "YES" if stab   else "NO"
    run_in_str = "YES" if run_in else "NO"
    print(f"│  Stabilised    : {stab_str}   Run-in complete: {run_in_str}")
    print(f"├── Classification {'─'*34}┤")
    print(f"│  IAQ Class     : {classify_iaq(iaq)}")
    print(f"│  Gas Detection : {classify_gas(gas_pct, bvoc, co2_eq)}")
    print(f"└{PRINT_DIVIDER}┘")

# ─────────────────────────────────────────────
#  INITIALISE SENSOR
# ─────────────────────────────────────────────
def init_sensor():
    print(f"\n{'═'*52}")
    print(f"  BME688 Gas Sensor – Radxa Cubie A7Z (Python)")
    print(f"  BSEC2 v2.6.1.0 | I2C bus {I2C_BUS} | addr 0x{I2C_ADDR:02X}")
    print(f"{'═'*52}\n")

    print(f"[INFO] Opening /dev/i2c-{I2C_BUS} at address 0x{I2C_ADDR:02X}...")
    try:
        sensor = BME68X(I2C_ADDR, I2C_BUS)
    except Exception as e:
        print(f"[ERROR] Failed to open sensor: {e}")
        print(f"        Check wiring and that /dev/i2c-{I2C_BUS} exists.")
        sys.exit(1)

    print("[INFO] Sensor initialised OK")
    return sensor

# ─────────────────────────────────────────────
#  RAW MODE  (no BSEC — temperature, humidity,
#  pressure, gas resistance only)
#  Uses multi-step heater profile directly.
# ─────────────────────────────────────────────
def run_raw_mode(sensor):
    print("\n[MODE] RAW — multi-heater profile, no BSEC IAQ")
    print(f"[INFO] Heater profile: {HEATER_STEPS} steps")
    for i in range(HEATER_STEPS):
        print(f"       Step {i+1:2d}: {HEATER_TEMP[i]:3d}°C for {HEATER_DURATION[i]}ms")

    step = 0
    while True:
        temp   = HEATER_TEMP[step]
        dur    = HEATER_DURATION[step]

        sensor.set_heatr_conf(
            cst.BME68X_FORCED_MODE,
            temp,
            dur,
            cst.BME68X_ENABLE
        )

        try:
            data = sensor.get_data()
            if data:
                data['raw_gas'] = data.get('raw_gas')
                print_data(data, step_index=step)
        except Exception as e:
            print(f"[WARN] Read error at step {step+1}: {e}")

        step = (step + 1) % HEATER_STEPS
        time.sleep(POLL_INTERVAL)

# ─────────────────────────────────────────────
#  BSEC MODE  (full IAQ, CO2 equiv, bVOC, etc.)
#  BSEC manages the heater profile internally.
# ─────────────────────────────────────────────
def run_bsec_mode(sensor):
    print("\n[MODE] BSEC — IAQ, CO2 equivalent, bVOC, gas %")
    print("[INFO] Setting sample rate: LP (every 3 seconds)")

    try:
        sensor.set_sample_rate(bsec.BSEC_SAMPLE_RATE_LP)
    except Exception as e:
        print(f"[ERROR] Failed to set BSEC sample rate: {e}")
        sys.exit(1)

    print("[INFO] BSEC started. IAQ accuracy starts at 0 (stabilizing).")
    print("[INFO] Accuracy reaches 3 after ~24h continuous operation.\n")

    consecutive_errors = 0

    while True:
        try:
            data = sensor.get_bsec_data()

            if data is None or data == {}:
                time.sleep(0.1)
                continue

            print_data(data)
            consecutive_errors = 0

        except KeyboardInterrupt:
            print("\n[INFO] Stopped by user.")
            break
        except Exception as e:
            consecutive_errors += 1
            print(f"[WARN] Read error ({consecutive_errors}): {e}")
            if consecutive_errors >= 10:
                print("[ERROR] Too many consecutive errors. Exiting.")
                sys.exit(1)
            time.sleep(1)

        time.sleep(POLL_INTERVAL)

# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────
def main():
    # Parse optional command-line argument: --raw or --bsec (default: bsec)
    mode = "bsec"
    if len(sys.argv) > 1:
        if sys.argv[1] == "--raw":
            mode = "raw"
        elif sys.argv[1] == "--bsec":
            mode = "bsec"
        else:
            print(f"Usage: python3 {sys.argv[0]} [--bsec | --raw]")
            print("  --bsec  Full BSEC2 mode: IAQ, CO2 equiv, bVOC  (default)")
            print("  --raw   Raw mode: multi-step heater, no BSEC IAQ")
            sys.exit(0)

    sensor = init_sensor()

    # ── Phase 1: Quick raw test to confirm sensor responds ──
    print("\n[INFO] Quick raw read to confirm sensor is responding...")
    try:
        sensor.set_heatr_conf(cst.BME68X_FORCED_MODE, 320, 100, cst.BME68X_ENABLE)
        raw = sensor.get_data()
        if raw:
            t = raw.get('raw_temperature', '--')
            h = raw.get('raw_humidity', '--')
            p = raw.get('raw_pressure', '--')
            if isinstance(p, float) and p > 10000:
                p = p / 100.0
            print(f"[OK]   Temperature: {t}°C | Humidity: {h}%rH | Pressure: {p:.1f}hPa")
        else:
            print("[WARN] No raw data returned — sensor may still be warming up")
    except Exception as e:
        print(f"[WARN] Raw test failed: {e}")

    time.sleep(1)

    # ── Phase 2: Main loop ───────────────────────────────────
    print(f"\n[INFO] Starting {'BSEC' if mode == 'bsec' else 'RAW'} mode...")
    print("[INFO] Press Ctrl+C to stop.\n")

    try:
        if mode == "raw":
            run_raw_mode(sensor)
        else:
            run_bsec_mode(sensor)
    except KeyboardInterrupt:
        print("\n[INFO] Stopped by user.")

if __name__ == "__main__":
    main()
