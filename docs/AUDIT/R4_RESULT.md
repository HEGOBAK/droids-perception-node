# R4 result (rl/audit_r4.py, rl/audit_r4_posthoc.py; logs results/AUDIT/r4_*.log, params results/AUDIT/r4/params.json): learned predictor trained in-family

Pre-registered comparison (R4_PREREG.md): L vs T = classic ABG tuned separately on each test family. Paired, 200 seeds 1300000-1300199, sim = plant G + firmware gate + noise 0.2. act = mean |d cmd| per tick, jerk = RMS pan second difference (sim true pan).

| family | T rms | S (pooled classic) rms | L_ridge | L_mlp | L_mlp - T: rms / act / jerk |
|---|---|---|---|---|---|
| R (rig RandomPath) | 0.929 | 1.007 | 0.933 | 0.869 | **-0.059 [-0.087,-0.032]** / **-0.107** / **-0.085** |
| sine0.25 | 1.058 | 1.372 | 1.791 | 1.313 | +0.256 [+0.227,+0.284] / -0.397 / -0.424 |
| still | 0.325 | 0.406 | 0.448 | 0.445 | +0.119 / +0.012 / +0.064 |
| D chirp (not in mixture) | 3.285 | 3.387 | 3.428 | 3.115 | -0.171 [-0.257,-0.085] / -0.127 / -0.125 |
| E stop-go (not in mixture) | 4.362 | 6.251 | 5.867 | 5.463 | +1.101 / +0.195 / +0.106 |
(All CIs of act/jerk differences exclude 0.) Training-set open-loop RMSE of the next-state prediction: ridge 1.20, MLP 0.81 deg (random split, optimistic).

**Registered decision (letter): the learned predictor is NOT a win.** Bar (a) needs L to beat T by >= 0.10 on both R and sine0.25: R -0.059, sine0.25 +0.256. Bar (b) needs L within +0.05 of T on both: sine0.25 fails. Predictions: L_ridge within +-0.05 of S on R and sine0.25: MISS on both (R 0.07 better, sine0.25 0.42 worse); L_mlp within +-0.15 of S: R hit-ish? no: 0.14 better on R (edge), sine0.25 0.06 better (hit); neither L beats T on R and sine0.25: hit. M15's "learned predictor killed" is therefore not overturned by the registered rule, but its out-of-family design was the weaker half of that decision (AUDIT F3): trained in-family, L_ridge is no longer 0.8 worse than the classic and L_mlp is the best single predictor of the three on R.

**Post-hoc, NOT registered (rl/audit_r4_posthoc.py, results/AUDIT/r4_posthoc.log): L_mlp vs the pooled classic S.** T is a per-family oracle (it needs to know which path it will face and be retuned for it); the deployable comparator for one fixed predictor is S, tuned on the same mixture and data.
| family | rms | act | jerk |
|---|---|---|---|
| R | -0.138 [-0.167,-0.110] | -0.109 | -0.061 |
| sine0.25 | -0.059 [-0.110,-0.006] | -0.190 | -0.066 |
| still | +0.039 [+0.012,+0.068] | -0.016 | +0.001 |
| D | -0.272 | -0.137 | -0.085 |
| E | -0.788 [-1.005,-0.625] | -0.178 | -0.111 |
L_mlp is better than the pooled classic on accuracy AND command activity AND turntable jerk simultaneously on 4 of 5 families (still is +0.04 RMS, the same size as the sim's unvalidated still noise).

How far to trust it: sim only. Rig validation of the sim covers moving-path RMS at 0 ms (R1) but NOT smoothness (M15 gate 7: sim jerk/activity off by up to 2x for PRED-type controllers), nor still, and latency slope is 2x steep. The comparison also leaves out the shipped controller: the rig's PRED (kp 3.5, ki 10) is far from all three arms (sim R RMS 1.7-2.0 vs 0.93 retuned), so a rig run must include the shipped PRED and a retuned classic, not only L. This is a lead worth a registered rig gate, not a result.

Proposed rig gate (needs the smoothness thread's rig; decision for the coordinator): port MLP (15 -> 64 -> 64 -> 1, ~5 k MACs per frame, trivial for the ESP32; features = last 8 (w, t) deltas + horizon) behind the existing `FILT` switch, then ABBA blocks on rand1/rand2/sine12/still6: shipped PRED, S (pooled classic params from r4/params.json), L_mlp (params L_mlp); metrics drift-corrected RMS, command activity and IMU turntable jerk (the rig jerk analysis exists in rl/m15_rig_jerk2.py). Bar: L_mlp beats S on RMS with CI < 0 and is no rougher on act and jerk; the pre-registration must be written before the firmware port.
