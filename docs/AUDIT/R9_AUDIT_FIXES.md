# R9: fixes after the Verification Engineer audit (no-rig items). Research log, newest step last

Branch `audit-fixes-pre-retest`, from `3dd27a1` (tip of `claude/project-thread-a7pt4j`). Nothing was retrained and no rig was used.
Each finding below was treated as a claim to check. Verdicts: **confirmed**, **confirmed with a correction**, or **not confirmed**.
Pre-registered scores are kept; every new score sits next to the old one and uses one rule for every controller.

## 1. Scoring: zero point taken while the camera moves. Verdict: CONFIRMED (and it matters for M11, much less for M11b)
- `host/analyze_trials.py --drift-correct` fits its zero line through the last 1 s of the re-home and done windows (dot at 0 deg). `host/rescore_audit.py` measures how far `pan` moves inside those windows: pan moved > 1 deg inside the window in **67 % (M11), 78 % (M11b), 72 % (M12 frozen2)** of windows; median peak-to-peak 3.2 / 5.7 / 3.9 deg. (M12 frozen, the failed first session, is 38 %.)
- Re-scored every trial of every controller with the same rule (`results/AUDIT/rescore_audit.md`). `nomean` = trial mean error removed, `detr` = a line fitted to the trial's own error removed (neither needs a still window; both are post hoc). `quiet` (zero line only from windows with pan moving <= 0.5 deg) leaves only 2-8 pairs, so it is reported but carries no weight.

| session, hypothesis | prereg (as published) | nomean | detr |
|---|---|---|---|
| M11 H1, RL - PRED | +0.214 [-0.124, +0.390] | +0.308 [+0.150, +0.595] | +0.332 [+0.173, +0.571] |
| M11 H2, PRED - PID | -1.557 [-2.805, -1.444] | -1.662 [-3.102, -1.464] | -1.672 [-3.099, -1.499] |
| M11b H1, RL - PRED | +0.158 [+0.012, +0.290] | +0.088 [+0.044, +0.122] | +0.083 [+0.033, +0.160] |
| M12 frozen2 H1, RL - PRED | -0.005 [-0.116, +0.075] | -0.016 [-0.082, +0.057] | +0.010 [-0.083, +0.093] |
| M12 frozen2 H2, RLA - PRED | +0.025 [-0.116, +0.139] | -0.014 [-0.120, +0.048] | +0.010 [-0.092, +0.043] |

- **Correction to the audit text:** the "about 0.3 deg worse, not no gain" holds for **M11 (standalone RL vs PRED)**: the CI moves from crossing 0 to sitting entirely above it. For **M11b (PRED + residual)** the zero-point fix makes RL *less* bad (+0.16 -> +0.08..0.09), still not better. M12 stays a null. The PRED-beats-PID result (H2) is unchanged. In every case RL is not better than the predictor.
- The first M12 session (`M12_frozen`) has raw RMS 4.3 for PRED, an unusable offset; its row in the rescore file is not evidence either way.

## 2. Ground truth: same gyro steers and scores; 60 ms screen delay inferred. Verdict: CONFIRMED (no fix possible without the rig)
- The firmware steers on the IMU pan (`imu_packet.pan_deg`, `firmware/main/exercises/m9/control.c:186`) and the score uses the logged `pan`, the same IMU integral. A gyro scale error or drift enters the controller and the score together. The 60 ms: `rl/measured.json` note says screen latency = M8 hidden 65 ms (stamp vs host flip log) minus camera ~5 ms. So the screen part is a difference of two numbers, never measured on its own. `analyze_trials.py` scores against the Mac's scheduled dot (`display_lag_ms=0`).
- **Plan to measure delay and angle independently (needs the rig, for when Chu is back):**
  1. *Angle truth:* print a protractor ring (0 deg at the camera axis, 1 deg ticks) and fix a thin pointer to the turntable by the existing screws (no tape or glue). Film from above with a phone at 120/240 fps through a full trial. Track the pointer offline (Mac, grading only). This gives an angle that the IMU never touched. Compare with the IMU `pan`: scale (deg per count), drift per trial, and reversal slack (static protractor steps, no gyro).
  2. *Screen-to-camera delay:* film the laptop screen and the ESP32's own status LED in one 240 fps clip. Toggle the dot at a known host time while the firmware blinks the LED on the first frame that sees the dot change. The clip counts frames between the screen change and the LED, so screen latency and camera exposure delay come out separately instead of as a sum.
  3. *Command-to-motion delay:* in the same overhead clip, count frames from the host's SERVO command (LED toggled at the command) to first pointer motion. This is the servo dead time measured without the IMU (M8 got 66 ms through the IMU).
  4. Re-score one old trial set with the video angle in place of the IMU. If the two disagree by more than the PRED-vs-RL differences (~0.1-0.3 deg), every comparison in the repo needs the independent score.

## 3. Simulator slack 3.35 deg vs ~1.1 deg. Verdict: CONFIRMED, but the old values were partly compensating
- `rl/audit_plant_slack.py` runs the same estimator (`host/analyze_m8.rev`) on the 3 rig reversal logs and on the sim plant fed the same commands: rig W_rev **1.101 / 1.072 / 1.113**; old `measured.json` (deadband 2.0, backlash 2.0) **3.346** with servo gain 0.874 (rig 1.25-1.27). R1's plant G (0.425 / 0.85): 1.011. Reversal tests fix only the sum; the deadband/backlash split is NOT identified (0.2/0.8 and 0.8/0.2 give the same W_rev).
- Checked on every metric the sim is used for (`rl/audit_plant_validate.py`, 100 paired draws, shipped PRED, legacy gate, rig medians from R1, rig jerk from `results/M15/rig_lat`):
  - At the sim's old default noise (rig_noise sampled 0.4-1.0) the old 2/2 plant looks BETTER on still6 (+5 % vs rig, plant G +122 %): too much slack and too much noise cancelled on the still dot.
  - At rig_noise 0.2 (the value R3 validated): still6 old -45 %, G +19 %, FIT (0.46/0.92) +9 %. Turntable jerk S3 (rig 0.60-0.63): old 0.20-0.25 (-60 %), FIT 0.72-0.77 (+20 %). Command activity S1 (rig 0.45-0.50): old 0.26-0.32, FIT 0.42-0.48. Error on the 8 rig cells: 5/8 within 25 % for old, G and FIT alike (old 6/8 at default noise).
  - **+120 ms latency is wrong for every plant** (+55 % / +92 %): the legacy freshness gate freezes the sim's PRED there. R1 already tested the firmware gate: it improves +120 but worsens +0 and still. So the audit's "stops the predictor sooner than the firmware" is true (AUDIT F1) and is NOT fixed here; it is a known gap, not a plant parameter.
- Change made: `rl/measured.json` now deadband 0.46, backlash 0.92 (1:2 split from R1's G, total scaled to the rig W_rev 1.095) and rig_noise 0.2; the old file is kept as `rl/measured_pre_audit.json`; `rl/make_measured.py` regenerates the new file. The new default sim, no overrides, gives 6/8 cells within 25 %, still6 -10 %, S3 0.72-0.76, W_rev ~1.0-1.1.
- Not done: the old 2/2 sim numbers in M10/M11 write-ups are not recomputed. Policies trained on the old plant stay as they are.

## 4. Smaller items
- `host/tests/test_m11.py` default policy `l4q` -> `h1` (the firmware weights come from `h1/policy.npz`, `policy_weights.h:2`). The test passes now (it failed before: max |C - numpy| 6.0 deg).
- `README.md`: the "RL adds about 25 %" sentence is withdrawn; the Dec 4 table is labelled a simulator forecast from a sim later found wrong; the claim now reads "I tested RL policies on hardware, and they did not beat the predictor." (Note: the README on `main` does not carry the 25 % text; this branch's does.)
- Training seeds: `rl/train.py` already accepted `--seed` (default 0) and R5 trained 3 seeds; the audit's "one seed" is true of the default only. New `rl/train_seeds.py` runs >= 3 seeds of one fixed configuration with `--fit --reward sq`.
- Reward vs score: `train.py` default reward is still L1 (`-|err|`) to keep old runs reproducible; it now prints a warning, and the driver uses `--reward sq`. Squared error summed over an episode is monotone in the RMS the rig scores (`sim.py` reward line), which is the match F8 asked for. R5 already used it.
- `rl/` and `host/tests`: the remaining 11 failing tests need `pygame` / `matplotlib` / `gymnasium`-class packages that the audit container lacks; the same tests failed before these changes (12 failures before, 11 after).

## What the retest still needs (next milestone, not done here)
Retrain >= 3 seeds with `train_seeds.py` on the corrected default sim, against the RETUNED predictor (the shipped PRED is not the strongest classic arm; gates 9-11), evaluate on identical paths and seeds, score with the drift-robust metrics above next to the pre-registered one, and require the sim to reproduce the +120 ms latency step first (the freshness-gate gap).
