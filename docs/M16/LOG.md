# M16 LOG — end-to-end latency (image -> servo), rig-first

Started 2026-12-22 (coordinator decision 18:30Z). Standing rules R1–R8 from docs/M15/LOG.md apply
(validate sim on each metric vs rig; identical paths/seeds; same tuning effort for baselines; drift-corrected RMS is the
primary rig metric; score accuracy AND smoothness; assert overrides took effect; don't run tools that write tracked files;
failed candidate => audit hypothesis, not certainty). Mac display latency (~60 ms) is OUT of scope: cutting it is never a win.

## Step 1 — rig latency budget (data: results/M15/rig_filt, 36 trials, PRED mode, 2026-12-22)

Measured directly from logged rig data (no sim):

| Stage | Value | Source |
|---|---|---|
| Camera frame period | median 140 ms (5–95%: 120–140), mean 135 ms | gap between frame_age_ms resets, 10115 frames |
| VSYNC -> fb_get (readout + JPEG) | mean 45.0 ms (max 90) | FBWAIT lines, 252 windows |
| Age of a frame at the first control tick that sees it (VSYNC-stamped) | median 105 ms, IQR 100–110, 5–95%: 96–114 | frame_age_ms drop events |
| => detection + queue + tick phase (age at first tick − FBWAIT) | ~60 ms, of which tick phase 0–20 ms (avg 10) => detection/handoff ≈ 50 ms | DERIVED, not directly logged (process_us is not in samples) |
| IMU lag (DLPF + hold) | ~20 ms | M8 |
| SG90 PWM/servo dead time | 46–64 ms | M8 IMU measurement |
| Exposure -> VSYNC | ~5 ms | M8 estimate (not re-measured) |
| Mac display (excluded) | ~60 ms | M8 |

Rig-side camera-to-motion total ≈ 105 (age at first use) + ~50 (servo dead time) ≈ 155 ms before the servo moves, on top of the
exposure offset. The largest single stages: detection/handoff (~50), servo dead time (~50, not removable: no hardware changes),
readout (~45). Frame period (140 ms) adds a further average 70 ms of staleness between samples, which is a sampling cost, not a latency stage.

Caveats (stated up front):
* `frame_age_ms` is quantized (10 ms steps in the data) and its zero is the VSYNC stamp, not the exposure; the detection stage is an
  inference. Direct measurement needs `process_us` and `fb_get_us` in the sample stream (a firmware logging change) — to be done before
  any claim about detection time.
* Only the controller-visible age is measured; the true exposure-to-photon-on-screen path is not (display excluded by decision).

## Step 2 — ceiling per removable stage (PLAN, to be pre-registered and committed BEFORE any run)

Sim: audit best-fit = firmware freshness gate (`SIM_PRED_GATE=fw`) + `rig_noise` scale 0.2, plant G.
Known validation state (docs/AUDIT/R1bc_RESULT.md): +0 ms within +19%; latency slope ~2x too steep (+2.0 vs +1.0 deg over +120 ms).
Consequence: sim ceilings are UPPER BOUNDS on benefit from latency cuts; any claim needs a rig check (rig is the judge).
Pre-registration will state: removable stages = readout/JPEG (smaller frame/ROI), detection/handoff (partial-frame detection), frame period;
ceiling = RMS gain (drift-corrected-equivalent, sim) of removing X ms from the age at first use, paired seeds, rig_noise 0.2, fw gate,
with the sim slope scaled by the measured rig/sim slope ratio (0.5) reported alongside the raw value.
Candidate gates come after, vs best classic baseline, on E and S3/S1.

## 2026-12-22 interruption note (gate 10 / R7, run on the shared rig)
The session was paused about 22:25Z, roughly an hour into the restarted gate-10 block 1; block 1 itself had completed (24 trials, 0 LIMP, 3 sessions x 8 files) before the pause, and the next block never started. The resume time of day differs from the original run (setup may have changed overnight: distance, room light, USB, Mac sleep); resumption waits for Chu's setup confirmation. Rig parked servo-off (build_m9_off) at the time of this check.
Block-1 stop-rule check (rig_g10_analyze.py --block1): shipped-PRED RMS within the sim bands and S/L within 1.5x A on in-family cells (passes), but the prereg's literal "peak |pan| > 20 deg in any trial" is TRIPPED once: S hm1, peak |pan| 20.37 deg at trial_t = -0.47 s (the pre-roll step to the first hold level, not scored; LIMP threshold is 22). Stopped per the rule; no relaxation applied.
