# R1 pre-registration: does the sim/firmware PRED freshness mismatch (AUDIT F1) explain the sim-vs-rig gaps?

Written before any R1 run. Code change already made (default behaviour unchanged): `rl/sim.py` `GATE["pred"]` ("old" = PRED needs frame age < 0.2 s, legacy; "fw" = PRED acts while a valid frame arrived < 0.5 s ago, as `control.c:237/235`) and `pred_active()`, used by `baselines.PIPred`, `m15_pred.PredCtl`, `m14_gate2a.VPred`.

Setup: plant G (backlash 0.85, deadband 0.425, gain 1.26, other params as `m15_gate1b.make`), shipped PRED (`pred_params.json`, DB 0.5, no retune: "fixed gains"), identical paths and seeds for both gates: seeds 800000-800099 (100 plant draws), 1500 ticks, first 150 dropped (= rig 30 s, discard 3 s). Paths: rig RandomPath (amp 15, max_rate 40, fmax 0.5, seeds 101 / 102), sine 12 deg 0.25 Hz and still 6 deg with the rig's 2 s smoothstep ramp. Latency: +60 / +120 ms added as `proc += extra` (same information as firmware LAT). Metric: RMS of the true error (bearing - pan): the sim has no IMU/screen offset, so it is the analogue of the rig's drift-corrected RMS. Statistic: median over plant draws (the draws' sd is ~1 deg, so means are not used).

Rig reference (drift-corrected medians, no IMU offset): rand1 / rand2 at +0, +60, +120 ms = 1.76/1.25, 2.04/1.55, 2.75/2.27 (results/M15/rig_lat/summary_driftcorrect.txt); M11b PRED session: sine12 1.52, still6 0.56 (results/M11b/analysis.md). 8 cells.

Predictions (written now):
* P1: fw-gate lowers PRED RMS at +0 ms by 15-35 % vs legacy on rand1/rand2; still6 falls below 0.8 (legacy: >= 1.0).
* P2: fw-gate latency steps are smaller than legacy: rand1 +60-step 0.2-0.6, +120 total rise 0.6-1.5 (rig 0.28 / 0.99).
* P3: fw-gate lands within +-25 % of the rig median on >= 6 of 8 cells.

Decision rule: F1 is CONFIRMED as the main cause of the sim/rig gap if fw-gate is within +-25 % of the rig on >= 6 of 8 cells AND legacy is outside +-25 % on >= 3 of them. If fw passes < 6 cells, F1 is real (logic differs) but not sufficient, and the sim stays unvalidated: reruns 2-5 are then reported as unvalidated, not as evidence. If fw passes >= 6 the fixed sim is the sim for R2-R4.
