# Host tools for M6: target screen + tracking analysis

The laptop screen is the target. `target_screen.py` draws a red dot whose **bearing** (angle seen
from the pan axis) follows a known path, and logs every line the ESP32 sends together with the bearing
that was on the screen at that moment. `analyze_tracking.py` turns that log into the ground-truth error
`bearing − pan`.

| file | what it does |
|---|---|
| `target_screen.py` | full-screen dot, calibration mode, trial runner, serial logger (CLI) |
| `target_paths.py` | geometry (bearing ↔ screen x) and the still / sine / step / random paths |
| `serial_link.py` | serial reader thread, pluggable parser (text `LOG,...` or `telemetry.py`), CSV log |
| `analyze_tracking.py` | RMS, p95, % valid, best-fit delay, plots → `figures/M6/` |
| `run_trials.py` | M11 session: pre-registered protocol, randomized reproducible order, one window, resumable |
| `analyze_trials.py` | M11 paired stats: Wilcoxon (one-sided) + Holm, median difference + bootstrap CI, plots → `figures/M11/` |
| `protocol_example.json` | example protocol (copy to `docs/protocol.json` and edit BEFORE the first trial) |
| `screen_cal.json` | written by calibration: px_per_mm, dot row, 0° shift |
| `tests/` | pytest + a fake ESP32 on a pseudo-terminal |

## Install (once, on the Mac)

```bash
cd ~/droids                       # the repo root: logs go to results/M6, plots to figures/M6
python3 -m venv .venv
source .venv/bin/activate
pip install pygame pyserial numpy matplotlib pytest
```

Run everything below from the repo root with the venv active.

## Geometry and sign

```
x_px = cx − sign · px_per_mm · D_mm · tan(bearing)        + bearing = LEFT (same as the servo: + = CCW from above)
```

* **D_mm = servo shaft (pan axis) → screen glass**, measured horizontally, not lens → glass. The lens sits
  in front of the shaft and turns with it, so "dot centred in the image" means "pan angle = bearing seen
  from the shaft". (Lens-based D is off by the lens–shaft distance, ~1-2 cm → a few % of angle at large bearings.)
* The camera looks at the screen the way you do, so its left is the screen's left. If your log shows pan and
  bearing with opposite signs, flip one with `--bearing-sign -1` (display) or `--pan-sign -1` (analysis).
* The paths are clamped to what fits on the screen (the whole dot stays visible). The setup screen shows the
  limit ("fits on screen: ±30.8°"). At D = 220 mm a 14" MacBook gives about ±30°; move closer for more.

## 1. Calibrate the screen (once per laptop / display setting)

```bash
python3 host/target_screen.py --calibrate
```

A white bar with 10 mm ticks is drawn; it *should* be 100 mm. Hold a ruler on the glass (don't press),
type what you measure (e.g. `97.5`) and press ENTER: the bar is redrawn at the corrected scale. Check it
again, fine-tune with ←/→ (0.1 %) or ↑/↓ (1 %), then **S** saves `host/screen_cal.json`.

Shortcut: `python3 host/target_screen.py --screen-width-mm 302` uses the visible screen width instead
(less accurate: bezels, rounded corners). `--px-per-mm 5.12` overrides the file for one run.

## 2. Line up the dot with the camera

```bash
python3 host/target_screen.py -D 220 --path still --no-serial
```

↑/↓ move the dot row to the camera's height (Shift = bigger steps). ←/→ move the 0° point if the rig is not
exactly centred in front of the screen (better: move the rig). **S** saves row and 0° shift; Q quits.

## 3. Trials

Each trial: setup screen (shows how many serial lines arrived: check the ESP32 is talking) → **SPACE** →
`MODE <x>` sent if `--mode` is given → 3 s countdown with the dot at its start position → run → 1.5 s hold
→ the program ends and prints the log path and the frame timing. ESC aborts (the log is kept).

```bash
# still target at +10° (left), 20 s
python3 host/target_screen.py -D 220 --path still --bearing 10 --duration 20 --mode PID

# sine: ±20°, 0.2 Hz (peak 25 °/s), 30 s
python3 host/target_screen.py -D 220 --path sine --amp 20 --freq 0.2 --duration 30 --mode PID

# step: jump between +15° and −15° every 2 s (latency / step response)
python3 host/target_screen.py -D 220 --path step --amp 15 --period 2 --duration 30 --mode PID

# random smooth path, ±20°, max 40 °/s; SAME --seed for the PID and the RL trial
python3 host/target_screen.py -D 220 --path random --amp 20 --max-rate 40 --seed 7 --duration 60 --mode PID
python3 host/target_screen.py -D 220 --path random --amp 20 --max-rate 40 --seed 7 --duration 60 --mode RL
```

Useful options: `--label run2` (goes in the file name), `--send "TEST HOLD 0"` (extra line sent after MODE at SPACE, repeatable, logged as a `sent` row), `--out results/M6/x.csv`, `--port /dev/cu.usbmodemXXXX`
(`ls /dev/cu.usb*`), `--dot-mm 30`, `--countdown 3`, `--autostart`, `--windowed`.
The log file is `results/M6/<path>-<mode>-<label>-<date-time>.csv`. All settings (path parameters, seed,
D, px_per_mm, screen size, clamp) are in its `# meta=` header line.

Without the robot: `--no-serial` (display only), or `--dry-run` (no window at all, autostart, for tests).

## 4. Analysis

```bash
python3 host/analyze_tracking.py results/M6/sine-*.csv --pan pan --valid-col pan_valid --skip 2
```

* `--pan` = the firmware column with the **measured** pan angle (IMU yaw on the turntable; default `pan`).
  Don't use the servo *command* (`theta`): the SG90 lags/backlashes behind it, which is exactly what we study.
* Column names come from the `LOG Header:` line. The firmware prints it at boot, usually before the script
  opens the port: the script keeps the last header it saw and copies it into the log, but if the board was
  booted long before, pass `--columns time_s,...,pan,...` (or have the firmware repeat the header).
* `--valid-col` (e.g. `imu_valid`) counts rows with 0 as invalid; `% valid` = valid rows / rows in the run.
* `--pan-offset` if the IMU zero (heading at boot) is not the screen's 0°: the `mean` error shows that bias.
* Output: RMS, mean, p95 |error|, max, % valid, rows/s, the USB delay after alignment, and the
  **best-fit tracking delay** (how many ms the pan lags the target) + `figures/M6/<name>.png`.
* Time alignment: each row is placed at its *device* time (`time_s`) converted to Mac time with a fitted
  offset + drift (lower envelope of arrival − device time); see the comment at the top of the script.

## 5. M11: the pre-registered paired trials

1. Write the protocol **before** any main trial: copy `host/protocol_example.json` to `docs/protocol.json`,
   set controllers, paths (with fixed seeds), `duration_s`, `discard_s`, `pilot_blocks`, `blocks`,
   `master_seed`, hypotheses. Commit it. The order of the trials follows from the file alone:

   ```bash
   python3 host/run_trials.py docs/protocol.json --plan          # prints the order + protocol hash
   ```
2. Run the session (one full-screen window for all trials; needs `pip install scipy` only for the analysis,
   and `pyyaml` only if the protocol is YAML):

   ```bash
   python3 host/run_trials.py docs/protocol.json -D 220
   ```
   SPACE starts. Each trial: `MODE <controller>` sent → dot at 0° for `rehome_s` → `countdown_s` at the
   start position → `duration_s` run → dot at 0° for `rehome_s`. Keys: **P** pause after this trial,
   **ESC** abort this trial (it is redone) and pause; on the pause screen SPACE continues, Q quits.
   Files: `results/M11/<block>-<path>-<controller>.csv` (P1 = pilot, B01 = main block 1) + `manifest.json`.
3. Crash, unplugged cable, flat battery? Run **the same command** again: finished trials are skipped,
   a half-written one is renamed `*.crashed-<time>` and redone. A different protocol in the same folder
   is refused (hash check), so the pre-registered order can't be changed silently.
4. Analyse (pilot blocks are always excluded from the result):

   ```bash
   python3 host/analyze_trials.py results/M11 --pan pan
   python3 host/analyze_trials.py results/M11 --pan pan --drift-correct      # if the IMU pan drifts
   ```
   Report → `results/M11/analysis.md` (also printed), plots → `figures/M11/rms_by_controller.png`,
   `figures/M11/rms_paired_differences.png`. `--drift-correct` fits a line through the pan readings in
   the last second of the 0° windows before and after each trial (needs `rehome_s` ≥ 1.5 s).

   Power: with 6 pairs the smallest possible one-sided Wilcoxon p is 1/64, so Holm with 2 hypotheses
   can only succeed if every pair agrees. Plan ≥ 4 paths × 6 blocks = 24 pairs per hypothesis
   (example protocol: 7 blocks × 12 trials × ~36 s ≈ 50 min plus pauses).

## 6. Tests (no hardware)

```bash
cd host && python3 -m pytest -q -s tests          # ~3 min: the M11 sessions run in real time
```

A fake ESP32 on a pseudo-terminal sends `LOG,...` at 50 Hz with a pan that lags the dot (150 ms camera delay
+ first-order servo), in bursts, with its own clock offset and 40 ppm drift. The tests check the path maths,
the CSV contents, that the analysis RMS equals the fake's own true RMS, the measured delay, and the frame rate.
For M11 the fake honours `MODE` (PID slow, PRED better, RL a bit better, or all equal for the null test)
and can add IMU drift; the tests check the order is reproducible, resume after a crash + the pause key,
that the planted effect is found, that the null fake shows none, and the drift correction.

## macOS gotchas

* **Retina / HiDPI:** pygame draws in macOS *points*, not physical pixels (a 14" MBP is 1512×982 points but
  3024×1964 pixels). Everything — calibration bar, dot, px_per_mm — uses the same units, so **always measure
  px_per_mm with the calibration mode of this script**, never from Apple's "pixels" spec. Re-calibrate if
  you change System Settings → Displays → resolution ("Larger text / More space") or use an external screen.
* **Serial port busy:** close `idf.py monitor` (Ctrl+]) and any other serial terminal first; only one program
  can open `/dev/cu.usbmodem…`. The script opens the port without toggling DTR/RTS so the ESP32 should not
  reset; if it does, wait for boot (gyro bias calibration: keep the rig still) before pressing SPACE.
* **Display:** turn off auto-brightness, Night Shift and True Tone, and fix the brightness (same for every trial):
  they shift the red the camera sees and can break the red threshold. Prevent the screen from dimming/sleeping
  during a trial (`caffeinate -d` in another terminal, or Lock Screen settings). Keep notifications off (Focus).
* **Full screen:** the script uses its own full-screen window on the main display. Run it from Terminal with the
  Terminal on the same display; if a macOS full-screen Space animation is in the first second of the log, use
  `--skip`. With vsync the loop runs at the display rate (60 Hz, or 120 Hz on ProMotion: still fine, every flip is logged).
* **Reflections / ambient light:** a dark grey background and no red objects in the camera's view.

## M8: measurement recordings

Firmware: `firmware/main/exercises/m8/` (build: `idf.py -B build_m8 -DM8_BUILD=1 build`; the default build stays M7).
New lines the board understands: `TEST HOLD <deg>`, `TEST STEP [amp]` (default 30), `TEST REV [dwell_ms [cycles]]`
(default 800 ms x 5), `TEST OFF`, `PING n` (answered `PONG n t_esp_us` on the reader task). While a TEST runs the tracker
is off, the log is 100 Hz, `mode` = TEST and `theta_cmd` is the angle the servo really got (1 us = 0.1 deg).

| file | what it does |
|---|---|
| `m8_record.py` | runs `target_screen.py` once per test with the right `--send/--sync/--jitter` (`--dry` prints them) |
| `m8_sync.py` | log reader + host <-> esp_timer clock from PING/PONG (lowest-RTT pings, serial-byte skew, start+end drift) |
| `analyze_m8.py` | latency L0, FOV/boresight/sign, still noise, servo tau/dead time/v_max, W_rev, W_poke -> `rl/measured_m8.json` |
| `tests/test_m8.py` | compiles firmware `test_seq.c` / `commands.c` with `cc`; plants parameters in synthetic logs and recovers them |

    python3 host/m8_record.py -D <mm> --out results/M8        # SPACE in the window for each test
    python3 host/analyze_m8.py results/M8/*.csv
