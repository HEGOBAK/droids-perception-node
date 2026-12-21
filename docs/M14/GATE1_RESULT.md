# M14 gate 1 result: motion-blur streak vs dot speed (pan still, raw frames)

> **LITERAL VERDICT: NO-GO.** Under the rule written before recording (GO = G0-G4 all pass; NO-GO if G1 or G4 fails), gate 1 is a NO-GO: **G4 fails (R2 0.89 < 0.90)** and **G1 passes only under a control I changed AFTER seeing run 1** (the pre-registered y-control |rho_y| <= 0.3 fails in both runs: -0.76, -0.43). The physical signal itself replicated, but gate 2 is a NEW pre-registered experiment; it does not overturn this verdict. Rule changes are documented in GATE1_PREREG.md amendments 2-3.


Pre-registration: GATE1_PREREG.md (3 amendments, all committed before the data they affect was analysed). Data: results/M14/gate1/<session>/ (raw frames, Mac schedule log, meta, session log). Reproduce: `host/m14_gate1_record.py` -> `host/m14_gate1_analyze.py <dir> --frozen results/M14/gate1/frozen_from_run1.json`, `host/m14_gate1_g4.py`.

## Pipeline facts (measured)
* OV3660, 160x120 RGB565, **no JPEG, no resize** (vision.c config; checksum-verified raw frames, 0 bad packets in 5 sessions).
* Auto exposure sits pinned at 784 lines (register 12544/16, VTS 783), gain 248: effective blur time **T = 39.8 ms** (slope of streak vs speed), consistent with 784 lines x ~0.051 ms/line.
* This capture ran at 3.7 fps only because of the serial transfer (4 Mbaud hex); the sensor/exposure properties are the same as in the tracker build.
* Sync Mac labels <-> frames: tau = 360 ms (transfer + readout), **error +-17 ms** (5 % cost window + 1/60 s display quantum), identical in run 1 and run 2; centroid-vs-schedule fit rms 0.15-0.25 px. Frames within +-(T/2) of a speed change are excluded from labels.

## Confirmatory run 2 (parameters frozen from run 1 + still-dot baseline; nothing refit)
| speed deg/s | 10 | 20 | 40 | 60 | 90 | 130 |
|---|---|---|---|---|---|---|
| measured streak px (mean) | 1.46 | 2.67 | 5.47 | 8.34 | 12.55 | 18.36 |
| predicted v*T px | 1.39 | 2.77 | 5.54 | 8.31 | 12.47 | 18.01 |
| Mann-Whitney p vs still | 1e-18 | 1e-39 | 1e-40 | 4e-40 | 3e-39 | 4e-38 |

rho(|v|, streak) = 0.98, R2 = 0.99 (run 1 identical: 0.98 / 0.99). Held-out |v| RMSE from ONE frame: **4.7 deg/s** (run 1: 4.1). 763 labelled frames.
Direction from the sign of the blob's x-y covariance (shear, likely rolling shutter): **86 % overall; by speed 20: 66 %, 40: 76 %, 60: 92 %, 90: 100 %, 130: 100 %** (run 1: 84 %, same trend). Skewness: 54-60 % (useless).

## Gates (pre-registered letter vs substance)
| gate | result |
|---|---|
| G0 data valid | PASS (99.8 % valid blobs, still cx std 0.02 px) |
| G1 existence | rho_x 0.98 PASS; original y-control (|rho_y| <= 0.3) **FAILS** (-0.76 run 1, -0.43 run 2); passes only under the **post-hoc effect-size control** I declared in amendment 3 (|d sigma_y| 0.1 px vs 18 px streak) |
| G2 held-out RMSE <= 25 | PASS (4.7) |
| G3 sensitivity <= 40 deg/s | PASS (significant already at 10 deg/s) |
| G4 causal (streak vs exposure, R2 >= 0.9) | **FAIL by the letter: R2 = 0.89** |

G4 detail (60 deg/s, fixed exposure 1/4, 1/2, 3/4, 1 of 784 lines): streak 4.7, 4.9, 6.3, 8.3 px (predicted if proportional 2.1, 4.1, 6.2, 8.3). Monotone and proportional from 3/4 to 1 (slope 0.049 ms/line = the line time), but at <= 1/2 exposure the streak does not shrink proportionally (apparent T ~ 22 ms). Extra check at 1/4 exposure: streak is linear in speed (1.7, 4.5, 9.6 px at 20, 60, 130) with apparent T ~ 21 ms, noisy (sd 1.7-3.9 px, dot peak 86 vs 131). Unexplained part: noise bias of the variance estimator at low brightness and/or a ~10 ms display-persistence floor; I did not isolate which.

## Prediction scoring
P1 raw/no JPEG: hit (fps 3.7 vs 5-8: miss, transport-limited). P2 T_eff 20-80 ms (guess 40): hit, 39.8. P3 streak at 40 / 130 deg/s: hit (5.5 / 18.4 px). P4 rho >= 0.9: hit. P5 y-control: **miss**. P6 held-out RMSE 10-25: **missed on the good side (4.7)**; "differencing as good or better": hit. P7 direction 50-70 %: **miss (86 %)**. P8 causal R2 >= 0.9 and 1.7-2.3x per doubling: **miss**. P9 sync <= 40 ms: hit.

## Verdict
* **Pre-registered rule, applied literally: NO-GO** (G4 fails; G1 only under a post-hoc control). I am not overriding my own rule silently.
* **Substance: the physical signal is real and replicated** (R2 0.99 across a 13x speed range, two independent runs, frozen parameters, effect proportional to exposure at the operating point, direction readable above ~60 deg/s). My G4 failure is a low-brightness estimator problem, not an absence of signal. I recommend a **conditional GO into gate 2, decided by Chu**, because it relaxes my own rule.
* **What gate 1 does NOT show (critical):** on constant-speed motion, differencing consecutive centroids is far more accurate than blur (0.3 vs 4.4 deg/s on frames where both are valid). Blur's possible edge is one-frame velocity (no waiting for a second frame, ~1 frame of latency), direction from shear, and speed changes inside a frame interval. None of that is tested yet. Also, |v| and direction come out of two scalar features (variance excess, xy covariance); a neural network is only justified if it beats those analytic features inside the tracker. Gate 2 should therefore be: PI+PRED with the two analytic features on accelerating/random paths vs differencing, before any network.
* Limits: one scene (grey background, dim red dot), horizontal motion only, auto exposure pinned at max in a dark scene; brighter rooms shorten exposure and G4 says the signal gets noisier; pan was still, so camera ego-motion (servo turning) adds its own blur that this gate did not measure.

## Sync follow-up: why tau = 360 ms (checked 2026-12-22)
* Not a label-timestamp bug. Flip timestamps are clean vsync (interval median 16.67 ms, p95 16.96 ms); ESP-to-Mac clock slope 1.0000003; tau is a fitted constant (sharp cost minimum, +-17 ms) and was 360 / 360 / 345 / 335 ms in four sessions.
* Most of it is the capture build's transfer: stamping at the END of the frame dump (what gate 1 used) adds the dump time. FEND minus header arrival = 211 +- 37 ms (77 kB of hex at 4 Mbaud). Stamping at header arrival gives **tau = 140-145 ms +-17 ms** (sessions sync_check, sync_check2). The tracker build has no dump, so 211 ms does not exist there.
* The remaining ~140 ms is the real display-to-frame-return delay of this rig. Known parts: sensor ~41 ms (frame time 783 lines x 2300 px; exposure midpoint to frame return), Mac display chain ~60 ms (earlier finding). ~40 ms is not measured independently (Python reader/GIL scheduling is the suspect). I did not isolate it, so I report 140 ms +-17 as the measured end-to-end figure and the split as an estimate.
* Robustness (auto_run2, tau moved +-50 ms by hand): |v| RMSE 4.7 -> 9.6 deg/s, direction 86 % -> 75-83 %, R2 0.99 -> 0.96, rho unchanged. So labels need tau to about +-20 ms, which the fit gives; a 360 ms error would have been visible as a bad fit (it is not: centroid fit rms 0.15-0.25 px). Streak length itself (the gate 1 headline) does not depend on tau because only in-leg frames are used.
* For gate 2 the controller does not use these stamps: truth there comes from the IMU pan angle vs the Mac bearing with the M8 latency calibration, not from this transport.
