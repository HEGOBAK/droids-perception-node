# M14 gate 1 - pre-registration (written BEFORE any frame is recorded)

Question: does one raw frame from the ESP32 camera (OV3660, 160x120 RGB565, no JPEG) carry a measurable,
speed-dependent motion-blur streak of the red dot, and is it informative enough to justify a network?

## Integrity rules (Chu, 2026-12-21)
* Mac dot schedule = LABELS ONLY (training/evaluation). Never an input at run time. Network input = camera frames (+IMU).
* Held-out data is never trained on. Here: fit on repeat A of each speed block, evaluate on repeat B (and the reverse); numbers reported for the held-out side only.
* All attempts are kept (results/M14/gate1/, including failed/aborted runs). Raw frames are stored (npz), label source = the Mac schedule log written at flip time.
* Time sync Mac<->camera is MEASURED and reported with its error (below); frames within the sync error of a speed change are excluded from velocity labels.

## Setup (fixed now)
* Firmware: `idf.py -B build_m14cap -DCAM_STREAM=1` (exercises/servo_test/cam_stream_main.c). Servo never initialised (limp), pan still. Auto exposure (AEC/AGC on) unless a block says manual. Per-frame: ESP timestamp at fb return, exposure regs 0x3500-02, gain 0x350A/B, HTS/VTS, sum32 checksum.
* Host: `host/m14_gate1_record.py` draws a 30 mm dot, level 0.5, full-screen, constant-speed triangle sweep between -16 and +16 deg bearing, D = 250 mm. Speeds (deg/s): 0, 10, 20, 40, 60, 90, 130, each 12 s, two repeats (A,B), order randomised with a fixed seed. Plus causal blocks: 60 deg/s at manual exposure levels (4 levels, 12 s each).
* Dot-coverage guard: a frame counts only if the dot blob (see below) is fully inside the image (not touching the border) and has >= 40 red-ish pixels; blocks with < 50 % valid frames are flagged and re-run (logged as a failed attempt, never deleted).

## Measurements (definitions)
* Dot blob: redness = R - (G+B)/2 (RGB565 expanded to 8 bit), background = frame median, blob = largest 8-connected component of pixels >= 50 % of the frame's peak redness.
* Streak length L = sqrt(12 * max(0, sx^2 - s0^2)) where sx = intensity-weighted std of the blob along x (px) and s0 = median sx over the speed-0 frames (box blur of length L adds L^2/12 to the variance). Same for y (negative control).
* True speed v for a frame = |dtheta/dt| of the schedule at (frame time + tau); frames within (|tau_err| + 1/60 s + exposure) of a turnaround are excluded.
* Sync tau: camera frame time = ESP timestamp mapped to Mac time by the lower envelope of (Mac receive time - ESP time); residual lag tau found by minimising the squared error between the blob centroid x and a linear-in-tan fit of the Mac-schedule x(t - tau) over the speed 10-40 blocks; error = half-width of the tau range where the cost is within 5 % of the minimum, plus the 1/60 s display quantum.
* Baseline for fairness: |v| from consecutive-frame centroid differences (same frames, ESP dt).

## Predictions (written first; scored afterwards, misses reported)
P1 Pipeline: raw RGB565 160x120, no JPEG (code already says so). ~5-8 fps.
P2 Effective exposure T_eff = slope of L (px) vs v (px/s): 20-80 ms, best guess 40 ms (AEC on a dark background pushes exposure long).
P3 Streak at 40 deg/s about 4-8 px, at 130 deg/s about 15-25 px (3.6 px/deg).
P4 Spearman rho(|v|, L) >= 0.9.
P5 y-streak (negative control) rho <= 0.3 in magnitude.
P6 Held-out |v| from blur: RMSE 10-25 deg/s over 20-130 deg/s. Consecutive-centroid differencing will be as good or BETTER at constant speed (70 % belief); blur's value would then be latency/single-frame, not accuracy.
P7 Direction (sign of v) from blur alone (x-skewness / xy covariance): 50-70 % accuracy, i.e. not reliably recoverable (a symmetric box blur has no direction).
P8 Causal test: L scales ~linearly with the exposure register (R^2 >= 0.9 over the manual levels, ratio 1.7-2.3 per doubling, unless the dot saturates).
P9 Sync error <= 40 ms.

## Gates and verdict (decided now)
G0 data valid: >= 90 % of frames pass checksum, >= 150 usable labelled frames per repeat overall, still block has centroid std < 1 px (pan really still).
G1 existence: rho(|v|, L) >= 0.8 AND |rho| of the y-streak <= 0.3.
G2 usefulness: held-out |v| RMSE (single-frame blur, linear fit through zero on the other repeat) <= 25 deg/s over speeds 20-130.
G3 sensitivity: lowest speed whose L differs from the speed-0 frames (Mann-Whitney, p < 0.01) is <= 40 deg/s.
G4 causal: L vs exposure register R^2 >= 0.9 on the manual blocks.
GO = G0..G4 all pass. NO-GO = G1 or G4 fails (no physical signal). Otherwise MARGINAL: report which gate and what a network could still add (e.g. direction, latency).
Not a gate but reported: blur vs differencing RMSE, direction accuracy, T_eff in ms.

## Amendment 1 (before the first real run; smoke test `results/M14/gate1/smoke1` only used to check visibility)
* Measured transport: UART console of the board at 4 Mbaud, text-hex packets, 3.7 fps (frame period 270 ms, bandwidth limited, NOT the sensor rate). Not JPEG, not resized: raw 160x120 RGB565, checksummed.
* Camera is not centred on the screen: bearing 0 appears at image x~35. Sweep is therefore centred at bearing -12 deg with half-width 14 deg (dot stays inside the image). Speeds are bearing speeds, unaffected by the offset.
* Block length 16 s (not 12 s) because of the lower frame rate. Auto exposure was observed pinned at exp20=12544 (784 lines, VTS 783) in the smoke test: P2 will be judged on the measured slope, not the register.
* Manual-exposure blocks need a reflash per level (CAM_MANUAL_EXP), so they are recorded as separate sessions (tags man_*), at 60 deg/s, repeats A and B.
