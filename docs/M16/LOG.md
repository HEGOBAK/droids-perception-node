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

## 2026-12-22 gate 10 (R7) full run stopped at session 13
After Amendment 4 the full run started at ~09:50 local (session 1). Blocks 1-4 (sessions 1-12, 96 trials) completed with no LIMP and no peak |pan| > 20 deg (watcher clean). In session 13 (block 5, FILT 0) sine07 failed the valid-target-frame guard 9 times in a row (81-89 % valid, < 90 %), the run_trials guard kept re-trying; I stopped it at that point per the stop rule (< 90 % valid frames, one rerun allowed). Session 13 holds 3 good trials (hm2, still4, tri20) + 9 `.invalid-*` sine07 files; sessions 14-15 never ran. Rig parked servo-off (a stuck run_trials process held the port and needed kill -9 before the park flash worked). Not analyzed: the registered design is 5 blocks; blocks 1-4 are complete and balanced (all three arms x 4) but analyzing them is a deviation, to be decided by Chu/coordinator and disclosed.

## 2026-12-22 gate 10 setup sweep before block 5 (Amendment 5, step 4)
Chu: nothing moved; hypothesis from Chu: wear/heat from ~2 days of Mac + ESP32 uptime. Caveat: the ESP32 had already been hard-reset by the park flash (build_m9_off) after the failure and was reflashed again (build_g9) before the sweep, so the ESP32-uptime part could not be tested as "unrebooted"; the Mac was not restarted. Sweep (docs/protocol_audit_g10_check.json, still dot, 8 s each, servo on, build_g9): valid-frame fractions chk_0 98.5 %, chk_m10 100 %, chk_p6 100 %, chk_p10 100 % (all >= 95 %, bar met). No image brightness / dot contrast is in the telemetry, so brightness could not be read. Outcome: the +6/+10 deg positions are fine for a still dot after the reset, which argues against a fixed geometric fault at that position; it is consistent with a drift (heat, uptime or light) that the reset cleared, but does not prove it. Block 5 starts under Amendment 5.

## 2026-12-22 demo video for interviews (NOT an experiment: single takes, no statistics, no new claim)
Goal: a side-by-side demo (live phone footage of rig + dot, logged traces beside it). Firmware build_g9 for the filming (as gate 11), parked afterwards with build_m9_off (servo off, the firmware it had). Geometry unchanged (D 341 mm, dot level 0.5). Phone footage and the finished video are kept OUTSIDE the repo (privacy); only scripts, protocols and run logs are committed.
* Camera: the Mac's own camera could not see the rig, so Chu filmed with a handheld phone. The first test picture came from the phone's Continuity Camera, not the Mac; neither was kept.
* Arms (same gains/paths for all, gate-11 path definitions verbatim, 15 s clips, order still4 / sine30 / rand4): 1 PI, deadband off (KP 8, KI 120, DB 0); 2 PI + deadband (DB 0.5); 3 PI + predictor, retuned classic (FILT 3); 4 PI + network predictor (FILT 4). Stage 1 vs 2 differ only in the deadband (the M10 still-dot jiggle fix).
* DROPPED: early-gain PI (KP 15, KI 120). Sim check (rl/baselines.PI on the audit plant, scale 1.10, amplitudes 3-6 deg): p95 peak pan 24-25 deg at every amplitude (limit 22), so it was not run. Stage 1 is therefore "deadband off at today's gains", not "early settings". The day-one setup (foam mount, wrong-sign run) was not recreated.
* Pre-flight: stages 3-4 on still4/sine30/rand4 = rows of results/AUDIT/r8_preflight.txt (pass; same arms, paths, geometry); PI KP 8 sim p95 peak pan 12.4 (sine30), 11.8 (rand4); one unfilmed rehearsal of all 12 clips (100 % valid frames with the on-screen label, peak |pan| <= 11.4, no LIMP, ACKs for MODE/DB/FILT present). Extra guard in host/demo_run.py: a clip with peak |pan| > 20 stops the run (never triggered; peak 13.1).
* Filming: Chu pressed SPACE per part (cues on the Mac screen, host/demo_run.py), one take per part, all complete (results/demo/film/, results/demo/takes.log). Close-up of the still-dot jiggle fix (same PI, DB 0 then 0.5): 3 takes, Chu pressed R after takes 1 and 2 (reason not logged); the last complete take (part1_take3) is the one used. Peak |pan| <= 7.5.
* Sync: the dot's red blob was tracked in the phone video and correlated with the logged bearing (|r| 0.80-0.99 main parts, 0.995 close-up); traces are DRAWN from the logs, the footage is not edited. Turntable motion tracking from the handheld video (phase correlation vs a static reference) was too noisy and sign-inconsistent to use, so the video makes no smoothness claim from pixels; the close-up frame-difference of the turntable region relative to the laptop (static) was 2.15x (jiggle off) vs 1.43x (on), consistent with the logs but only a rough check.
* Error shown = drift-corrected (bearing - (pan - pan0), pan0 linearly interpolated between the pan read with the dot at 0 deg before and after each clip). Raw IMU error is misleading here: stage 4's still clip read +2.5 deg raw, but the camera-measured error was 0.2 deg (RMS 0.23), i.e. a per-run IMU offset (pan read -3 deg with the dot at 0), not a miss. Camera-measured error (e x 22.28) agrees with the drift-corrected one within about 1 deg RMS on every clip.
* Descriptive numbers from the logs (single takes): still4 servo updates/s 26 (stage 1) vs 0 (stages 2-4), raw pan wobble 5.8 deg vs <= 0.2; sine30 drift-corrected RMS 3.3 / 3.4 / 1.8 / 2.0 and best-fit lag 260 / 260 / 20 / 20 ms; rand4 2.5 / 2.5 / 1.6 / 1.6. Plain PI has the calmest command (activity 11 vs 27 / 22 deg/s on sine30) and lags; stages 3 and 4 are indistinguishable. No network win is claimed.
* Tools: host/demo_run.py (runner, labels, cues), host/demo_analyze.py, host/demo_metrics.py, host/demo_frame.py (framing aid), docs/protocol_demo.json, docs/protocol_demo_closeup.json.
* Follow-up (same day): layout fixes (long stage-2 title no longer collides with the path label; close-up footer wrapped) and a 50 s highlight cut (close-up jiggle fix off/on, then stage 2 vs stage 3 side by side on the same sine, time-aligned from each clip's logged run start, real speed). Video assembly scripts (compose*.py) live in the session scratch folder, not in the repo; the videos and raw footage are not committed.
