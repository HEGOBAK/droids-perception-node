# M9 results

Rig: D = 250 mm, board on the M9 build (`idf.py -B build_m9 -DM9_BUILD=1`), `host/m9_report.py` for metrics. Error = bearing - pan.

## Firmware (`firmware/main/exercises/m9/`)
- `control.c` = M8 control + the M7 re-tune (PAN_SIGN -1, zero after 1.5 s centring, STABILIZE off, PI 15/120). The M8 copy still had PI 10/10 and STABILIZE on.
- Boresight: `e_ref = tan(b)/tan(HFOV)`, PI uses `e - e_ref`; `b` = -1.39 deg (M8) by default, `BORE <deg>` at run time.
- `pipred.c/.h` (pure C, host-tested): 64-entry pan history, `w = pan_at(capture - L0) - atan(e tan HFOV) + b`, alpha-beta-gamma, predict, RL features.
- `MODE PRED`: PI on `e_p = -(w_pred - pan)/HFOV` with its own gains, + FF + backlash inverse, bumpless in/out, falls back to the PI when no estimate.
- `PRED,t,pan,pan_at(now-200ms),w,v,w_pred,e_p,reason,red_px,blobs` text row every 10 ticks (debug; silence before M11).
- Constants: `rl/pred_params.json` -> `m9/pipred_params.h` (L0 = 0.065 s from M8, HFOV 22.28). Not tuned on the rig.

## 1. Bias correction (step 0)
| run | BORE | mean(bearing - pan) | RMS |
|---|---|---|---|
| M7 re-tune sine/random (no correction) | - | -1.8 .. -2.3 | 3.5 - 5.3 |
| still 0 deg, PID, 30 s (`still-PID-bias0-b139-*`) | -1.39 | **-0.33** | 1.30 (hunting around the deadband) |

One bearing only. Not yet confirmed at +-10 (see the blocker).

## 2. Target visibility (resolved) (19:17 - 19:30 local)
Camera held at 0 (`TEST HOLD 0`), dot on a 0.1 Hz sine of +-20 deg (`sine-nomode-vis-sweep-*`): share of valid frames per true bearing:

| bearing | -20..-15 | -15..-10 | -10..-5 | -5..0 | 0..5 | 5..10 | 10..15 | 15..20 |
|---|---|---|---|---|---|---|---|---|
| valid | 4 % | 62 % | 95 % | 72 % | 45 % | 26 % | 0 % | 0 % |

Earlier today (M8 scale test, M7 re-tune random run) the same sweep was 100 % valid. At a still +10 deg the first frame was valid (207 red px), the PI swung to 12.8 deg, then `too small (noise)` with 1-14 red pixels for the whole run (`still-PID-p2-b10-*`, `still-PID-dbg-b10-*`). `still-PID-p2-b-10-*` ends at the +-20 limit with the dot lost. Hold runs at 0/6/12/18 deg with the dot at +10 (`still-nomode-hold*`): valid 9 / 0 / 0 / 12 %.
Not touched: screen, lid, brightness (display reads 168 nits, 50 %). Vision thresholds are identical to M7 (`diff m4/vision.c m8/vision.c` only changes timestamps). Suspect: lighting / auto-exposure or a shifted rig. Needs a physical check; P1-P5 wait for it.

After Chu turned the room light on the same sweep was 100 % valid in every 5 deg bin (`sine-nomode-vis-sweep2-*`). Cause: room light (dusk), not the firmware or the rig.

## 3. P1-P4
| check | result |
|---|---|
| P1 pan_at vs pan | pan_at lags pan by about 190 ms (5 Hz rows, 10 ms grid; expected 200) |
| P2 still +10, PID | w mean 11.05, std 0.71 (pan mean 11.07, pan std 1.07); error bias -1.08 |
| P3 sine 20 deg 0.25 Hz | v peaks +40 / -39 deg/s (expected 31): the filter overshoots, PID pan lags ~355 ms and w is noisy |
| P4 | PRED on a still dot is NOT like PID: see P5 |

## 4. P5: PID vs PRED (RMS bearing - pan, deg, skip 8 s)
Only repeat 1 is usable (see 5). Repeats 2 and 3 of all 6 configs have pan frozen at 0 (servo/IMU not following, see 5).

| path | PID r1 | PRED r1 |
|---|---|---|
| still +10 | 1.13 | 20.45 |
| sine 0.25 Hz, 20 deg | 6.75 | 13.66 |
| random seed 1 | 2.48 | 24.27 |

PRED with the sim-tuned `rl/pred_params.json` (kp 40, ki 20, ff 0.5, bl 2) is unstable on the rig: pan swings through the +-20 limit with a ~5 s period, the filter speed estimate reaches +-80..140 deg/s on a still dot. L0 (65 ms) and HFOV (22.28) match M8, so per the guide the next step is M10 T1-T3 (sim fitted to M8, `baselines.py tune`), not hand tuning.
Likely cause (not tested): `e_p` is recomputed every 20 ms from the fresh IMU pan, so the PI sees no camera delay but the plant still has 66 ms dead time and the sim gains were tuned for a different plant (PID rig gains 15/120 vs the sim's 20/40).

## 5. Problems on the rig
- Repeats 2/3 (and one earlier b10 run): the PI drives theta to +-19.5 right after the centring hold, pan stays at 0 (-0.01..-0.04), the dot stays on the same side in the image (e = +-0.5) and the stall guard latches (`STALL at -19.5`). Open-loop `TEST HOLD 8/15/19` and `TEST STEP 10` in between moved the turntable normally (pan 10 / 17.7 / 22.6). Intermittent (b10r repeated cleanly: RMS 1.52, bias -1.08). Unexplained: servo/turntable sticking at the first big move, or the IMU yaw not registering. Needs a physical look (cable on the mast, servo power).
- The remaining bias is not a constant: IMU zero is taken wherever the centre pulse points, so mean(bearing - pan) varies per boot (-0.33, -1.08, +3.0, -5.0 seen). BORE fixes only the camera part. For comparisons use RMS without bias.

## 6. Servo failure traced (after the repeats)
Run-by-run table (start e, end theta/pan, pan range): every run up to `random-PRED-pred-random1-r1` moved; that run ended with pan +35.5 deg at theta 0 (past the +-20 limit), and **all 12 later runs (r2, r3)** have pan frozen at 0.0 and the dot stuck on one side of the image (e = +0.3..+0.6), whatever the PI commands. Open-loop `TEST HOLD 15` (`still-nomode-hchk15b-*`) now gives pan 0.0 and e = 0.8 for the whole hold; at 19:34 the same command gave pan 17.7. So the turntable no longer follows the servo with identical pulses: not the PI, not the centring hand-off, no resets or brownouts in the logs (no RESET_REASON / rst lines, TIMING 20.00 ms, 0 late, 0 drops). The loud noise Chu heard fits a servo that is driven but not turning the turntable (stripped gear or loose horn / screw), or one jammed against a stop. The PRED run that swung to +35 is the likely trigger. Two earlier +10 / -10 failures (19:18 to 19:29) were probably the same fault showing up intermittently.
The `pan_at lags pan by 190 ms` number is the intended 200 ms offset of the debug column, not a bug.
Repeats 2 and 3 are void; they need a rig check before redoing.

## 7. Hard cutoff (firmware, after the servo failure)
`m9/control.c`: latched `limp` when |pan| > 22 deg (fresh IMU) or the stall guard latches, in every mode: `servo_release()` (new in `m3/servo.c`, compare = 0, no pulses) every tick, text frame `LIMP pan=.. stalled=..`; cleared only by reboot. Built and flashed, NOT run on the rig (servo under repair). Note `TEST HOLD 19` reads pan about 23 and would now trip it: use holds up to 15.

## 8. Remote diagnosis (nobody at the rig)
- Gentle open-loop holds on the M9 build, dot still at 0, camera as ground truth (`still-nomode-g*`): `TEST HOLD` +-5, +-10, +-15 all give pan 0.0 and the dot at e = +0.58..+0.64 in the image, the same for every command. No dead zone, no position dependence: no motion at all, and the camera sits about 13 deg left of where the IMU zero is.
- Known-good M8 build (`idf.py -B build_m8 -DM8_BUILD=1`, unchanged code from the earlier working tests), `TEST HOLD 10` (`still-nomode-m8build-h10-*`): pan -0.03, e 0.55. Still no motion. Every run reboots the board (fresh servo init), so a stopped timer left by PRED / stall guard is ruled out. The M9 code is not the cause.
- Parked: the board now runs a servo-off build (`idf.py -B build_m9_off -DM9_BUILD=1 -DM9_SERVO_OFF=1`): servo_release() after init, never drives the pin. Reflash a normal build to use the rig again. Remaining suspects (need hands): slipped horn / stripped gear / servo or its 5 V supply.

## 9. After the servo wires were reseated (orange/red jumpers had come off)
`TEST HOLD 10` moved again (pan 11.3). Servo was never damaged.
**PID repeats (normal M9 build, LIMP cutoff on), RMS deg, three repeats:**
| path | r1 | r2 | r3 | mean |
|---|---|---|---|---|
| still +10 | 1.13 | 2.37 (0.94 without bias) | 1.29 (0.97) | 1.6 (1.0 without bias) |
| sine 0.25 Hz, 20 deg | 6.75 | 6.84 | 6.74 | 6.78 |
| random seed 1 | 2.48 | 2.39 | 2.62 | 2.50 |
PID is repeatable to about 0.1 deg on the moving paths; the still run varies only through the per-boot IMU-zero bias.

**PRED with the M10 T3 constants** (`m9/pipred_params.h`: kp 10, ki 20, L0 0.065, alpha 0.5, beta 0.7, gamma 0.1, lead 0, ff 0.75, bl 1): one still +10 trial (`still-PRED-pred2-still-trial-*`): pan swung -15.3 .. +22.6, the LIMP cutoff tripped at 22.6 and parked the servo (RMS 12.6 from there on). Still unstable on the rig, so no further PRED runs were made: the sim's win (3.8 vs 6.3 deg) does not transfer, as the coordinator suspected. The cutoff did its job: no overshoot to +35.
Open: why the predictor loop is unstable here. Untested ideas: `e_p` is computed from the 100 Hz IMU pan every tick while the servo has 66 ms dead time and a 1 deg deadband; ff 0.75 on an absolute w_pred with a zero offset between IMU and screen frames; the filter speed estimate overshoot (+-40 vs 31 deg/s).
