# M14 gate 2a result (sim kill-gate): does a per-frame blur velocity help PI+PRED?

**Outcome: KILL (pre-registered rule). Gate 2b (rig) is not run.** Pre-registration: GATE2A_PREREG.md (committed before any run). Code: rl/m14_gate2a.py, empirical sensors rl/blur_sensor_run{1,2}.npz (built from gate-1 frames with frozen parameters, host/m14_make_sensor.py), kappa frozen on train seeds before the one-shot test (rl/m14_gate2a_kappa.json). Raw outputs: results/M14/gate2a_test_run{1,2}sensor.txt, results/M14/gate2a/*.npz.

Test: 200 paired seeds (200000-200199), RMS tracking error in deg (20 s episodes), paired difference vs PI+PRED (A) with 95 % bootstrap CI. Sensor = gate-1 run 1 (run-2 sensor gives the same picture within 0.02 deg).

| path | A (PI+PRED) | B1 magnitude, sign from filter | B2 magnitude + shear sign | O oracle (true velocity) |
|---|---|---|---|---|
| sine0.25 | 3.479 | +0.030 [-0.041, +0.104] | **+0.129 [+0.054, +0.208] worse** | -0.119 [-0.188, -0.045] |
| sine0.5 | 7.842 | -0.142 [-0.180, -0.104] | -0.012 [-0.074, +0.049] | -0.487 [-0.546, -0.428] |
| random | 2.405 | +0.008 [-0.091, +0.086] | +0.078 [-0.018, +0.150] | -0.087 [-0.190, -0.007] |
| still | 0.886 | -0.093 [-0.206, -0.009] | -0.084 [-0.197, +0.003] | -0.114 [-0.246, -0.015] |

Decision rule: B1 or B2 must beat A on BOTH random and sine0.5 with CI above 0 and mean gain >= 0.15 deg. Neither does (B1: random +0.008, i.e. no effect; B2: worse on two paths). **Even the oracle, a velocity sensor with zero error, gains only 0.087 deg (3.6 %) on random**, below the bar.

Reading:
* The information about target speed is not what limits PI+PRED here. The alpha-beta-gamma filter already estimates speed well enough; the residual error comes from the actuator (backlash, SG90 speed limit, dead time), consistent with M11-M12 where three ML approaches hit the same floor.
* The sensor itself behaves as gate 1 said: magnitude is good (RMSE ~4 deg/s), but shear sign is only reliable above ~60 deg/s, so using it as a hard sign (B2) hurts at low speed; resolving the sign from the filter (B1) is neutral.
* kappa was at the lowest grid value (0.2) for all variants on the train seeds (larger values degrade), which is itself a sign that extra velocity data conflicts with the filter's time alignment (the sim's unknown capture delay).
* Side finding, not a goal: on `still` all variants reduce RMS by ~0.09-0.11 deg (CIs mostly touching 0): velocity measurement mildly damps jitter. Not pre-registered as a claim.

Predictions: Q1 (oracle 0.05-0.30 on random and sine0.5): random hit (0.087), sine0.5 miss (0.487, above range; that path saturates the rig anyway). Q2 (B1 <= 40 % of oracle): hit (random 9 %, sine0.5 29 %). Q3 (B2 worse than B1 on sine0.25, may be negative): hit. Q4 (no harm on still): hit (improves).

Limits: sim, not rig. The sim does not model blur-induced centroid bias, and the sensor was characterised at constant speed with a still pan. A positive result would not have proven the rig gain; the negative result is stronger because it uses the ceiling (oracle): a sensor-side improvement of this kind cannot reach the 0.15 deg bar here.

## What this project can honestly claim after M14
1. Measured physics: one frame of this $-class camera carries a speed signal (streak = speed x 39.8 ms, R2 0.99, replicated with frozen parameters; speed to ~4.7 deg/s from a single frame; direction readable above ~60 deg/s via rolling-shutter shear). Gate 1's literal verdict was NO-GO on two pre-registered technicalities (see GATE1_RESULT.md).
2. Measured ceiling: giving PI+PRED a perfect velocity sensor improves tracking by <= 0.09 deg RMS on random paths. The bottleneck is the actuator, not perception. That is a transferable engineering lesson and it comes with the experiment that proves it.
