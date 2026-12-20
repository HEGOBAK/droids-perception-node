# M7 re-tune (PAN_SIGN fix, zero after centring, PI re-tune)

Rig: D = 250 mm, board on the M7 build. All runs: MODE PID, `--send ZERO`, skip first 4 s, error = bearing - pan (host/m7_retune_report.py).

## Firmware changes (`firmware/main/exercises/m7/`)
- `pan_imu.c`: PAN_SIGN default -1 (M8: +15 deg command read -27 with +1).
- `control.c`: 1.5 s hold at the centre pulse, then pan_ref is taken (ZERO), tracking starts after. Host `ZERO` still works any time (deferred until centred).
- `control.c`: STABILIZE = false. On this rig the IMU rides on the turntable the servo itself drives, so `pan - last_theta` is the servo's own error. With the correct sign it is an integrator (gain 1/tick) behind ~66 ms dead time: it limit-cycles (M8: pan wandered 0..22 deg; model: span 36 deg for every gain). Re-enable only for a base that moves independently.
- `control.c`: KP 10 -> 15, KI 10 -> 120 (deg of command per unit e; e = 1 is 22.3 deg). +-20 deg limit unchanged.

## Gain choice (`host/m7_retune_sim.py`)
Model: L0 65 ms, frame 135 ms, dead time 66 ms, gain 0.93, play 1 deg, half-FOV 22.3. Stable (still-target span < 3 deg) up to KI ~120; limit cycle at KI >= 160 (KP 10) and at KP 30. Real plant is slower than the model (sim RMS ~3.5 at KI 80, rig 6.5), so no gain above KI 120 was tried.

## Rig results (sine 15 deg, 0.25 Hz, 40 s)
| KP / KI | RMS | RMS no bias | bias | p95 | clamped | pan range |
|---|---|---|---|---|---|---|
| 10 / 80 | 6.46 | 6.19 | -1.84 | 10.2 | 0.0 % | -14.2..18.9 |
| 10 / 110 | 5.67 | 5.16 | -2.33 | 8.7 | 0.0 % | -14.0..18.6 |
| **15 / 120** | **5.26** | 4.94 | -1.79 | 8.3 | 0.1 % | -15.4..19.6 |

At 15/80-120 the pan follows with gain 0.97 and 32 deg (355 ms) phase lag at 0.25 Hz: the remaining error is delay (65 + ~68 hold + 66 + servo), not gain.
For reference the old M7 (wrong sign, PI 10/10, sine 15 deg at 0.15 Hz) gave RMS 23.05, 5.1 % clamped (`results/M7/`).

## Random live U7 (seed 1, amp 20, max rate 40 deg/s, 120 s, KP 15 / KI 120)
RMS 3.47 deg (2.90 without bias), p95 6.8, max 11.9, clamped 2.7 %, drift -0.49 deg/min (linear trend of the error), valid 100 %, pan -13.6..16.8 (inside +-20).

## Caveats
- Constant bias ~ -1.8..-2.3 deg: matches M8 boresight (-1.39 deg) plus servo play; not corrected here.
- "Drift" on the sine is +2.8 deg/min but a linear fit to a periodic, lagged error over 36 s is not a drift measure; gyro drift from M8 is 0.9 deg/min.
- `clamped` flag also counts the 3 deg/tick rate limit and the pulse clamp.
- Only one run per gain setting; no repeat.
