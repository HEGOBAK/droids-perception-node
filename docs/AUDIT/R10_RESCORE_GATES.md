# R10: rescoring M10, M11 and rig gates 9-11 with the zero point fixed and with a camera-only score. Research log, newest step last

Branch `audit-rescore-gates`, into `audit-fixes-pre-retest` (R9). No rig, no sim, no retraining, no preregistered file changed. This is a **post hoc** robustness check: the preregistered scores stay the published ones and sit next to every new score. Scripts: `host/rescore_gates.py` (reuses `rescore_audit.py`, `analyze_trials.drift_fix` and the gate analyzers' trial loader). Full tables: `results/AUDIT/rescore_gates.md`; every per-trial score: `results/AUDIT/rescore_gates_trials.json`. Reproduce: `python3 host/rescore_gates.py score && python3 host/rescore_gates.py report`.

## 1. Do M10 and the gates have the zeroing problem at all? (checked first)
- **Gates 9, 10, 11: yes, the same rule as M11.** Their published score is `analyze_trials --drift-correct`: a zero line from the last second of the re-home and done windows. Pan moved more than 1 deg inside those windows in 56-69 % of windows for arm A (shipped PRED) and arm S (retuned classic), but in **95-98 % for arm L (learned MLP)** in all three gates (median peak-to-peak 2.0-3.0 deg for A and S, 3.5-3.8 for L). So the zero line is least reliable for exactly the arm the ML claim is about. The mean amount the rule subtracts also differs by arm (A ~0, S -0.4..-0.5, L -0.1..-0.3 deg).
- **M10: no.** There is no re-home window (ZERO at start, `rehome 0`); the published number is RMS with the trial mean removed, which is exactly the `nomean` score here. The M10 weakness is the other one (section 3): the IMU steers and scores. Reproduction check: with the first 8 s dropped, the script gives the published a15 numbers (sine PID 4.97, PRED 2.39; random 1.83 / 1.07). Dropping 3 s instead differs by up to 0.05 deg, so 8 s is used (dead end, section 5).
- **M11** (PRED vs PID, for claim 1): zero windows moved > 1 deg in 44 % (PID), 77 % (PRED), 81 % (RL) of windows; the zero rule shifted PRED by +1.16 deg on average, PID by +0.36.
- **Reproduction:** for all 276 gate trials the script's `prereg` equals the gates' published RMS to 1e-6 (asserted in the script), so old and new columns use the same trials.

## 2. Scores (fixed before any claim was tested; same rule for every controller)
`prereg` (published), `nomean` (trial mean error removed), `detr` (line fitted to the trial's own error removed), `prereg_l50` (prereg with the truth 50 ms later, the fitted screen delay), `cam_sd` and `cam_rms` (camera only, no IMU: the dot's angle in the image on new frames only; centred / not centred). `nomean`, `detr` and `cam_sd` also remove a real constant bias, so only `cam_rms` and `prereg` can judge a still dot. Tests as in the gate analyses (pairs = block x path; mean difference, bootstrap CI over pairs, one-sided exact Wilcoxon), plus a CI that resamples whole blocks, which is the stricter one because pairs in a block share a boot. No multiplicity correction: the pattern over scores is what counts, not single p values.

## 3. Results (negative = first controller better; all CIs 95 %; `cam_sd` = camera only)
### Claim 1: PI + predictor beats PI. **Holds, on every score.**
| set | path | published | camera only | other scores |
|---|---|---|---|---|
| M10 (a15 + m9gate, 6 pairs) | sine 15 deg | -2.87 [-3.14,-2.64] | -2.51 [-2.76,-2.28] | all CIs exclude 0 |
| M10 | random | -0.89 [-1.09,-0.69] | -0.65 [-0.72,-0.57] | all exclude 0 |
| M11 (6 blocks) | sine15 | -3.14 [-3.41,-2.83] | -2.62 [-2.70,-2.53] | all exclude 0 |
| M11 | random | -0.63 [-1.40,+0.25] (not significant) | -1.02 [-1.06,-0.97] | nomean -1.52 [-1.61,-1.44] |
The M11 random result is **stronger** once the zero is fixed: the published CI crosses 0 only because PRED's zero line was off by ~1 deg. The gain is a moving-path gain: on the still dot PRED is not better (cam_sd +0.17, nomean +0.12; cam_rms favours PRED by -0.74 only because PID rests off-centre inside its deadband). The night `c-` set (PID 8/120) is not pooled: its random PRED r1 contains a stall (pan stuck near -10 deg for 12-16 s), 4.1 deg here, so that set's random difference is +0.09 [-1.0,+2.2] (n = 3). `results/M10/night/night.log` lists the same trial as 1.03 deg; I could not reproduce that figure from the raw log (unresolved, dead end 5c). The a15 and m9gate sets, which Learning/M10.md uses, are consistent with each other.

### Claim 2: retuned classic S beats shipped PRED A. **Holds in gate 11 and on random paths; weaker or gone elsewhere under camera-only.**
| gate, paths | published | camera only | nomean |
|---|---|---|---|
| 9, all moving | -0.153 [-0.23,-0.07] | **-0.028 [-0.11,+0.07]** | -0.110 [-0.18,-0.02] |
| 9, random | -0.232 [-0.30,-0.17] | -0.113 [-0.16,-0.06] | -0.190 |
| 9, sine12 | +0.006 | +0.142 [-0.03,+0.34] | +0.051 |
| 10, in-family moving | -0.155 [-0.21,-0.10] | -0.080 [-0.14,-0.01] | -0.143 [-0.19,-0.09] |
| 10, sine30 | -0.130 [-0.23,-0.03] | **+0.070 [-0.03,+0.15]** | -0.066 [-0.15,+0.01] |
| 10, out-of-family | -0.273 [-0.45,-0.09] | -0.090 [-0.24,+0.06] | -0.161 [-0.31,-0.01] |
| 11, all moving | -0.186 [-0.26,-0.10] | -0.164 [-0.20,-0.13] | -0.228 [-0.28,-0.18] |
| 11, sine30 | -0.301 | -0.188 [-0.27,-0.11] | -0.281 |
S is a whole retuned controller (PI gains, lead, feed-forward, calibration), not only a better predictor. Random paths: S wins on every score in all three gates. Sine: it wins in gate 11, ties in gate 9, and in gate 10 the win disappears camera-only. Gate 9's overall win is carried by the random paths. The still-dot bar (H3) is not a rescoring question for this claim; the S-A still differences are small and mostly not significant on any score (table in `rescore_gates.md`).

### Claim 3: learned MLP L vs retuned classic S. **Not supported; the published gate-9 win and the random-path wins do not survive the camera-only score.**
| gate, paths | published | camera only | nomean |
|---|---|---|---|
| 9, all moving | -0.164 [-0.23,-0.10] | **+0.035 [+0.00,+0.07]** | -0.106 [-0.14,-0.07] |
| 9, random | -0.202 | +0.016 [-0.01,+0.04] | -0.141 |
| 10, in-family moving | +0.063 [-0.13,+0.28] | +0.189 [+0.04,+0.36] | +0.127 |
| 10, random | -0.206 [-0.26,-0.16] | -0.007 [-0.05,+0.03] | -0.094 [-0.13,-0.05] |
| 10, sine30 | +0.600 | +0.580 | +0.568 |
| 11, all moving | -0.023 [-0.09,+0.04] | +0.095 [+0.05,+0.15] | +0.024 |
| 11, random | -0.122 [-0.22,-0.01] | +0.046 [+0.01,+0.08] | -0.086 [-0.16,-0.00] |
| 11, sine30 | +0.214 | +0.316 | +0.256 |
Reading: under the IMU-based scores L keeps a small random-path edge (about -0.09 to -0.14 deg with trial means removed, down from -0.12..-0.21 published); under the camera-only score the edge is zero on random paths and L is equal or worse elsewhere (CI above 0 in gate 9 moving, gate 10 in-family and gate 11 moving), including sine30 in both gates that ran it (+0.2..+0.6 deg on every score). There is no path group where L beats S with the camera-only CI below 0. Because L's own zero windows are the least still (section 1) and the IMU steers and scores, the IMU-scored random-path edge cannot be told apart from a scoring artifact with the data in hand; the camera-only score has its own limits (below). Either way, this does **not** support an ML gain, and the "13 % on gate 9" must not be quoted.

## 4. What changed in the claims
- PI + predictor beats PI: unchanged, M11 random strengthened. Say "on moving paths"; not on a still dot.
- Retuned classic beats shipped PRED: holds in gate 11 and on random paths in gates 9-11 on every score; on sines it is gate-11-only. Shrinks to about half camera-only in gates 9-10.
- Learned MLP beats retuned classic: weaker than the project notes say (no longer a random-path advantage on the camera-only score).

## 5. Dead ends and caveats (kept on purpose)
a. **M10 skip.** First run used 3 s of discard, giving PID sine 4.96 / PRED 2.41 against the published 4.97 / 2.39. Tried 0, 1, 2, 3, 5, 8: only 8 reproduces all four published numbers, so `M10_SKIP = 8`.
b. **Camera "new frame".** The 2026-12-22 check treated `target_fresh` as a new frame; that flag stays true for ~200 ms, so frames were counted 2-3 times. Here a frame is new when `frame_age_ms` drops. The earlier numbers reproduce within 0.01-0.02 deg (gate 10 S-A in-family camera SD -0.080 vs -0.079; gate 9 L-S moving +0.035 vs +0.031), so the earlier conclusions stand.
c. **night.log vs raw log**, `random-PRED-c-random-r1`: 1.03 vs 4.14 deg. The raw trace shows pan and command near -10 deg while the dot is between -3 and +4.7 deg for 4 s. Not resolved; the set is excluded from the pooled claim and shown separately.
d. My first per-set M10 code was a stub that did nothing; replaced before any result was read from it.
e. **Camera-only limits.** The camera sees the pointing error at capture time (about `frame_age` earlier), at 7 fps; a predictor that aims ahead is judged at that older moment; the screen's delay is part of what the camera sees; a constant offset needs `cam_sd`, which would also hide a real constant bias. It is a second, independent view, not the truth. The truth needs the overhead-video angle of R9 section 2 (rig, not done).
f. All of this is post hoc and not corrected for multiple tests. Not covered: M11b (no PI arm; RL vs PRED already in R9), the demo logs (not a paired design), the old M9 runs before the PI fix.
