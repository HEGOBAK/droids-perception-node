# Droids: can RL fix what cheap hardware breaks?

**One line:** an ESP32-S3 camera on a $3 SG90 pan servo tracks a red dot that moves across a laptop screen. The camera is slow (a frame every ~135 ms that shows the world ~100–300 ms ago) and the servo is sloppy (deadband, backlash, lag), so the M5 PI controller trails anything that moves. The question: how much of that can a classical predictor fix, and does a small RL policy add anything on top, *on the real rig*?

![rig](mount/previews/01_hero_iso.png)

## The thesis

**Use embedded signal processing and RL to get around the limits of cheap hardware**: a laggy camera, a sloppy servo, a base that gets bumped, and (in Phase 2) a wide-beam HC-SR04 that can't say where an object is. The flaws are measured first, the classical fix comes second, and RL has to beat that fix. Along the way the project shows core EE skills: fixed-rate control on FreeRTOS, a binary UART protocol with CRC, sensor characterization, and soldering (a perfboard harness instead of a custom PCB).

**Deadline path:** M6–M11. **Phase 2:** P2, HC-SR04 RL mapping, only after M11 is written up.

## The honest version of the claim

A simulator check (Dec 4, before you build anything) gave this:

| Controller (sim, ground-truth RMS error) | still | sine 0.25 Hz | random |
|---|---|---|---|
| A: your M5 PI | 0.65° | 9.2° | 5.3° |
| B: PI + latency predictor (classical) | 0.65° | 2.2° | 1.5° |
| C: PI + RL residual that sees the predictor's numbers | 0.97° | 1.6° | 1.3° |

**Status of this table (corrected 2026-12-24, audit):** it is a Dec 4 *simulator forecast*, kept for the record, and the simulator it came from was later found to be wrong (sim servo slack ~3x the rig's, see `docs/AUDIT/`). The "RL adds ~25 %" idea that used to follow it is **withdrawn**: later RL policies looked 30-40 % better in sim but were not better on the rig (M11b: 0.158° worse; M12 null; see `Learning/M11.md`). What the hardware supports: **the classical predictor gives the big win, and I tested RL policies on hardware, and they did not beat the predictor.**

So the big win comes from the **predictor**, which is signal processing you write in M9. The Dec 4 sim also suggested that RL helps only *if* it gets the predictor's estimates as inputs (RL with raw inputs lost to the predictor by ~2° in that sim). Two more things the sim showed:
- If the latency you measure is wrong, the predictor falls apart, and RL with raw inputs degrades most gracefully. **Measuring latency (M8) is the most important step of the project.**
- Training takes minutes on a laptop. Your time goes into understanding, debugging and running trials, not compute.

The result you report is the hardware trial in M11, whatever it says. "The classical predictor captured most of the gain and RL added no significant benefit" is a real, defensible result.

## Hardware: what you already own

ESP32-S3 CAM board, SG90, GY-521 IMU, half breadboard, jumpers, USB-C cable to the Mac. The printer only replaces the cardboard and foam with a stable rig ([mount/](mount/README.md)): base clamped to the desk, turntable on the servo horn, ESP32 and IMU on the turntable, a mast that holds the cable above the axis. The IMU now rides with the camera, so it measures the **true** pan angle in the world frame, which keeps the camera locked on the target even if the base is twisted or bumped (checked in M6 D3, compared across controllers in M11 R7b). The target is a red dot drawn by `host/target_screen.py`, which knows exactly where the dot is: that's your ground truth, with no second robot and nothing to buy.

The HC-SR04P is used only in the phase 2 stretch.

## The path

| M | Title | You finish with | When |
|---|---|---|---|
| [M6](Learning/M6.md) | Printed rig, screen target, PI baseline | the rig built, pan from the gyro, baseline numbers on moving targets | Dec 4–8 (US) |
| [M7](Learning/M7.md) | Binary frames over the USB cable | 25-byte frames with CRC at 50 Hz, commands back, a parser that passes 17 tests | Dec 10–11 |
| [M8](Learning/M8.md) | Measure the flaws | latency, servo lag, deadband, backlash, FOV, noise: each a number with a plot | Dec 12 |
| [M9](Learning/M9.md) | The classical predictor | PI + predictor on the ESP32, the baseline RL has to beat | Dec 13–14 |
| [M10](Learning/M10.md) | Simulator and RL training | the sim set to your M8 numbers, a trained residual policy, sim results | Dec 15–16 |
| [M11](Learning/M11.md) | RL on the ESP32 and the real result | the policy in C at 50 Hz, pre-registered paired trials, CIs, write-up | Dec 17–23 |
| [P2](Learning/P2.md) | Stretch: HC-SR04 next-best-view mapping | only if M11 is done | after Dec 24 |

**Before you fly (Dec 9):** print the rig (M6 A1–A2) and finish M6. If D1 runs late, record only still, sine 0.25 and random (3 runs each). Pack the rig, the cable and a spare SG90. Nothing after M6 needs the makerspace.

**Budget:** about 60–95 hours from M6 to M11. That is tight, so plan for the cuts below from the start.

**If time runs short, cut in this order:** P2, the M8 wiggle log, M10 T2, the M11 video, then the 0.5 Hz paths. Don't cut M7: M8–M11 read its binary frames. Never cut M8: without measured latency the predictor and the sim are guesses.

## What each part proves (for the application)

| Skill | Evidence |
|---|---|
| Embedded | fixed-rate control on FreeRTOS, a binary protocol with CRC and resync, a gyro-based angle estimate that also rejects base disturbances, a 1,400-MAC network running every 20 ms on a microcontroller |
| Signal processing | measured latency and servo flaws, an alpha-beta predictor that compensates the camera delay |
| RL | a simulator fitted to your measurements, domain randomization, a residual PPO policy, sim-to-real |
| Research method | a strong classical baseline, a protocol written before the trials, paired statistics, an honest result |
| Hardware | a printed rig designed for repeatability, with a fit test and a measured setup, plus a soldered perfboard power/I2C/servo harness (M6 A7) |

## Where a reviewer will push (answer these in M11)

1. **"Isn't your PI a strawman?"** Yes, that's why the main comparison is RL vs PI + predictor, not RL vs M5.
2. **"Couldn't you just buy a better servo or camera?"** Sure. The method is the point: cheap, slow sensing is everywhere in low-cost robots.
3. **"Is your simulator right?"** M10 overlays sim and real on a held-out log.
4. **"How do you know the true angle?"** The dot's position on the screen (known) and the gyro on the turntable.
5. **"What if RL ties?"** Then say so, and say where it helped and where it didn't.

## Folder

| Path | What |
|---|---|
| `Learning/` | M0–M11 and P2. Short steps, each with a **Check** and a **Worklog** line |
| `firmware/` | your ESP-IDF code; each milestone in `firmware/main/exercises/m<n>/` |
| `host/` | target screen, logger, analysis (given); `telemetry.py` (you write it in M7) |
| `rl/` | simulator and baselines (given), your training script (M10) |
| `mount/` | the printed rig: STLs, source, checks, [README](mount/README.md) |
| `tests/` | checks you run with `python3 -m pytest -q tests` |
| `results/`, `figures/` | your logs and plots, per milestone |
| `docs/` | [PROTOCOL.md](docs/PROTOCOL.md) and the older reference docs |

`explainers/` and `report/` stay out of git.
