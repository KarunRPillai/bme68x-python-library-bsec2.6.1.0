# BME68x + BSEC2 2.6.1.0 Install Guide — Raspberry Pi Zero W (ARMv6)

A clean, start-to-finish install for the pi3g `bme68x-python-library` with the
Bosch BSEC2 2.6.1.0 AI library, on a Raspberry Pi Zero W (ARM1176 / ARMv6),
running Raspberry Pi OS Lite (Bookworm), headless over SSH.

This guide bakes in every fix needed for ARMv6 so a fresh board installs without errors.

Assumptions in examples:
- Username is `zero`, venv lives at `~/68X`. Adjust paths if yours differ.
- BME688 sensor is at I2C address `0x76` on bus 1 (`/dev/i2c-1`).

---

## Why ARMv6 needs special care (read once)

Three things trip up an ARMv6 install specifically:

1. The library's C source hardcodes the I2C bus path. On a Radxa it may be
   `/dev/i2c-7`; on a Pi it must be `/dev/i2c-1`. You edit the source before building.
2. The BSEC2 architecture is chosen at build time by the `BSEC2` environment
   variable. On the Zero W you must set NO variable, so the build picks the
   `PiThree_ArmV6` library. Setting `BSEC2=32` links an ArmV8 blob whose
   instructions the Zero W cannot run, producing "Illegal instruction".
3. `setup.py install` needs setuptools inside the venv, and the header-copy step
   needs root, so you run it as the venv's Python under sudo.

---

## Step 1 — Enable I2C (headless, no desktop)

```bash
sudo raspi-config nonint do_i2c 0
sudo reboot
```

After reboot, confirm the bus device exists:

```bash
ls /dev/i2c-*      # expect /dev/i2c-1
```

---

## Step 2 — Install system prerequisites

```bash
sudo apt update
sudo apt install -y i2c-tools python3-dev python3-venv git unzip
```

`python3-dev` is required or you'll get a "Python.h missing" error during build.

---

## Step 3 — Confirm the sensor is physically present

```bash
i2cdetect -y 1
```

You should see `76` in the grid. Prove the chip responds by reading its ID register:

```bash
i2cget -y 1 0x76 0xD0    # expect 0x61 for a BME688
```

If `76` is missing or the ID read errors, stop and fix wiring before continuing.
No software change fixes a bus that can't see the chip.

---

## Step 4 — Add your user to the i2c group

```bash
sudo usermod -aG i2c $USER
```

Log out and back in (fresh SSH session) so the group takes effect.

---

## Step 5 — Create the virtual environment

Bookworm requires a venv. `--system-site-packages` lets it see apt-installed packages.

```bash
cd ~
python3 -m venv --system-site-packages 68X
cd 68X
source bin/activate      # prompt now shows (68X)
```

---

## Step 6 — Install setuptools inside the venv

Newer venvs don't ship setuptools, and very new setuptools rejects the legacy
`setup.py install` command, so pin below 81:

```bash
pip install "setuptools<81"
```

---

## Step 7 — Clone the library

```bash
cd ~/68X
git clone https://github.com/pi3g/bme68x-python-library.git
```

The folder it creates may be named `bme68x-python-library` or
`bme68x-python-library-bsec2.6.1.0` depending on the release. Use whatever it is.

```bash
cd bme68x-python-library*    # cd into the cloned folder
```

---

## Step 8 — Add the licensed BSEC2 binary (manual download)

The BSEC2 library is licensed and cannot be scripted. Download it yourself:

1. Go to Bosch's BME688 software page and download `bsec2-6-1-0_generic_release.zip`
   (July 2024 — the ONLY supported release for this library version).
2. Copy it to the Pi. From your laptop:

   ```bash
   scp bsec2-6-1-0_generic_release.zip zero@<pi-ip>:~/68X/bme68x-python-library/
   ```

3. On the Pi, inside the library folder, unzip it next to `README.md`:

   ```bash
   unzip bsec2-6-1-0_generic_release.zip
   ```

Confirm the ArmV6 BSEC library is present:

```bash
find bsec2-6-1-0_generic_release -path "*PiThree_ArmV6*" -name "libalgobsec.a"
```

You should get one hit under `bsec_IAQ_Sel/.../PiThree_ArmV6/`.

---

## Step 9 — Fix the hardcoded I2C bus path in the C source

The C module hardcodes the bus device. Point it at the Pi's bus 1:

```bash
sed -i 's#/dev/i2c-7#/dev/i2c-1#g' bme68xmodule.c
grep -n "I2C_PORT" bme68xmodule.c        # both lines should read /dev/i2c-1
```

(If a fresh clone already says `/dev/i2c-1`, the sed simply does nothing — harmless.)

---

## Step 10 — Build and install with the ArmV6 BSEC library

This is the critical ARMv6 step. Build with NO `BSEC2` variable so setup.py's
`else` branch selects `PiThree_ArmV6`. `env -u BSEC2` force-clears it for this
command; `sudo -E` keeps the venv; the absolute venv-python path ensures the
venv's setuptools and interpreter are used.

```bash
# clean any previous build artifacts first
rm -rf build dist bme68x.egg-info

sudo -E env -u BSEC2 /home/zero/68X/bin/python3 setup.py install
```

Watch the output: the algo path it links should contain `PiThree_ArmV6`.
Build is slow on a single-core ARMv6 — let it finish, it isn't hung.

---

## Step 11 — Verify the import

```bash
python3 -c "import bme68x; print('OK')"
```

---

## Step 12 — Run the forced-mode example

```bash
cd examples
```

Make sure the example uses your address/bus. The constructor is
`BME68X(i2c_addr, debug_mode)` — the second argument is DEBUG, not the bus
(the bus is compiled in from Step 9). For a `0x76` sensor:

```bash
grep -n "BME68X(" forced_mode.py         # confirm it reads BME68X(0x76, ...)
# if it says 0x77, change it:
# sed -i 's/0x77/0x76/g' forced_mode.py
```

Run it:

```bash
python3 forced_mode.py
```

Success looks like: `INITIALIZED BME68X`, `VARIANT BME688`, `INITIALIZED BSEC`,
`BSEC VERSION: 2.6.1.0`, followed by a data dict with real `raw_temperature`,
`raw_pressure`, `raw_humidity`, `raw_gas`.

---

## Reading the first output correctly

- `iaq_accuracy: 0`, `iaq: 50.0`, `co2_equivalent: 500.0` are PLACEHOLDER defaults.
  BSEC is not calibrated yet. This is normal, not a fault.
- `stabilization_status` and `run_in_status` count UP as the sensor burns in.
- Leave the sensor running continuously ~24 hours. Accuracy fields climb from
  0 toward 1/2/3 and IAQ/CO2 become real values.
- BSEC applies a default ~5°C temperature offset for self-heating. In a case,
  actual self-heating differs — tune the offset once burned in if temperature
  accuracy matters.

---

## Troubleshooting quick map

| Symptom | Cause | Fix |
|---|---|---|
| `No module named 'setuptools'` | venv lacks setuptools | `pip install "setuptools<81"` (Step 6) |
| `could not create '/usr/include/.../*.h': Permission denied` | header copy needs root | run install under `sudo -E` with venv python (Step 10) |
| `wrong I2C adress: Bad file descriptor` + Segfault | C source opens wrong bus (`/dev/i2c-7`) | edit to `/dev/i2c-1` and REBUILD (Step 9) |
| `Illegal instruction` after `VARIANT BME688` | linked ArmV8 BSEC blob on ARMv6 CPU | rebuild with NO `BSEC2` var (Step 10) |
| `Python.h` missing during build | no dev headers | `sudo apt install python3-dev` (Step 2) |
| sensor not in `i2cdetect` | wiring / bus | fix hardware before any rebuild |

---

## Two source-tree facts your clones inherit

A disk image cloned from a board built this way is already correct, because both
fixes live in the source:

1. `bme68xmodule.c` bus path is `/dev/i2c-1`.
2. Built with no `BSEC2` variable, so the ArmV6 blob is linked.

Only caveat: never leave `BSEC2=32` (or `=64`) set in a shell profile like
`~/.bashrc`. A future rebuild would then relink the wrong-arch blob and the
"Illegal instruction" crash returns. If in doubt, always rebuild with
`env -u BSEC2` as in Step 10.

---

## One-shot condensed sequence (after prerequisites + I2C enabled + BSEC zip copied in)

```bash
cd ~
python3 -m venv --system-site-packages 68X
cd 68X && source bin/activate
pip install "setuptools<81"
git clone https://github.com/pi3g/bme68x-python-library.git
cd bme68x-python-library*
unzip -o bsec2-6-1-0_generic_release.zip
sed -i 's#/dev/i2c-7#/dev/i2c-1#g' bme68xmodule.c
rm -rf build dist bme68x.egg-info
sudo -E env -u BSEC2 "$(pwd)/../bin/python3" setup.py install
cd examples && python3 forced_mode.py
```
