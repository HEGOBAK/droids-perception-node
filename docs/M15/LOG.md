# M15 research log (append-only; every entry timestamped, dead ends included)

Format per entry: time, hypothesis, pre-registration commit, code, data paths, result, decision.

## 2026-12-22 (session clock) - setup
* Context: M14 gate 2a (docs/M14/GATE2A_RESULT.md) killed the velocity-sensing barrier: a perfect velocity oracle gains PI+PRED only 0.09 deg. Bottleneck hypothesised to be the actuator (backlash, deadband, rev gain 1.26, dead time, slew).
* M15 hypothesis H1: an inner loop on the IMU (classic backlash inverse / inner PI, or a small network trained on commanded-vs-IMU angle) improves PI+PRED tracking. A network only counts as ML result if it beats the classic baseline.
* Integrity rules: pre-registrations committed before runs; train/test seeds separate; Mac ground truth only for labels/evaluation; every attempt logged; no relaxing of a pre-registered rule without disclosure.
* Env: sim venv rebuilt at scratchpad (python3.12 + numpy + gymnasium); project .venv lacks gymnasium.
* Gate 1 pre-registration committed: 4f58a13 (docs/M15/GATE1_PREREG.md). Next: write rl/m15_gate1.py, tune O1 on train seeds 400000-400039, then single test run on 500000-500199.

## Gate 1 result (run on test seeds 500000-500199; code rl/m15_gate1.py; raw: results/M15/gate1_test.txt, results/M15/gate1/test.npz; prereg 4f58a13 + amendment 1)
* Official decision rule (amended: O1 vs retuned flawed baseline A1): random -0.252 [-0.321,-0.183], sine0.25 -0.711 [-0.795,-0.627] -> both >= 0.15, CI < 0 -> **PROCEED (provisional)**.
* Vs shipped A: random -0.851, sine0.25 -1.986. But A1 (retuned in sim, same grid/seeds) already gets -0.599 / -1.275: most of the "gain" is retuning, not actuator. Honest actuator gain is the O1-vs-A1 numbers.
* O0 (shipped gains on perfect plant) is WORSE than A on sine0.25/still: shipped ff 0.75 and gains compensate gain 1.26. Predictions: Q1 miss (random -0.21 ok, sine0.25 -0.07 outside 0.3-1.5 for O0), Q2 miss (O1-O0 = 0.64 > 0.3), Q3 not testable (ablations not retuned; X_back -0.06 random), Q4 MISS (O1 hurts `still` +0.24 vs A1).
* **BUG DISCLOSED:** the `dead` override has no effect (Rig builds its command FIFO in __init__ from params["dead"]; overriding rig.p afterwards does not resize it). X_dead = 0.000 exactly and O0/O1 still contain the 46 ms dead time (+ imu_lag untouched). The oracle in this run is therefore "perfect except dead time". This weakens the oracle (conservative for the PROCEED decision) and is arguably the more relevant ceiling, since no inner loop can remove dead time. Fix + corrected ablations come in gate 1b (below), on fresh seeds.
* Side note: single-flaw ablations without retuning are uninformative (removing gain 1.26 un-tuned hurts) -> gate 1b retunes every ablation.

## Gate 1b result (fresh test seeds 600000-600199; code rl/m15_gate1b.py [dead FIFO fixed]; raw results/M15/gate1b_test.txt, gate1b/test.npz; each variant retuned on train seeds, params rl/m15_gate1b_params.json; prereg Amendment 2, committed before the run)
Paired diff in deg RMS vs retuned flawed baseline A1 (A1 random 1.734, sine0.25 2.112, still 0.844):
| variant | random | sine0.25 |
|---|---|---|
| R_back (no backlash/deadband) | -0.121 [-0.161,-0.070] | -0.004 |
| R_gain (gain 1.0) | -0.040 (ns) | -0.371 [-0.447,-0.295] |
| R_lag (tau, vmax ideal) | +0.039 (ns) | +0.225 worse |
| R_dead (no dead time) | -0.165 [-0.200,-0.132] | +0.048 (ns) |
| P (everything perfect) | -0.269 [-0.365,-0.167] | -0.894 [-0.983,-0.806] |
* Decision (rule from Amendment 2): qualifying flaws are R_back and R_dead (random) and R_gain (sine0.25); not only dead time -> candidate NOT killed. But the honest ceiling is small: perfect actuator = 16 % on random; effects are non-additive; ~0.12 deg of it needs dead time removal, which no feedback inner loop can give.
* Predictions: R1 miss (backlash not the largest), R2 miss (static gain matters on sine0.25: the retune grid does not absorb it), R3 hit on random / miss on sine, R4 hit.
* Devil's advocate: (a) sim plant values (backlash 2, deadband 2, gain 1.26) are assumed/ambiguous -> gate 2 must identify them on the rig; (b) the gain flaw is static, so a one-line calibration (command / gain) would capture it, no ML needed; (c) realisable inner loop gain <= oracle minus dead-time share, so a rig-visible gain is likely ~0.1 deg.
* Next: gate 2 = does the IMU resolve backlash / deadband / gain / dead time (existing M8 data first, rig second).

## Gate 2 offline result (prereg: Gate 2 section of GATE1_PREREG.md, committed before the run; code rl/m15_gate2_replay.py; raw results/M15/gate2_replay.txt)
* 2a PASS: IMU pan on the rig log has sample-noise MAD 0.0000 deg in holds, smallest nonzero step 0.010 deg -> it resolves a 0.3-1 deg hysteresis easily. (Zero noise in holds suggests the IMU firmware freezes pan when still; fine for this purpose, noted.)
* 2b NOT FAITHFUL (prediction hit): replaying the recorded command sequence of the rig REV test through the sim plant (measured.json nominal: deadband 2, backlash 2, gain 1.26) gives W_rev 3.175 deg; the rig log gives W_rev 0.383 (my estimator reproduces host/analyze_sysid.py exactly: 0.383, gain 1.168, 37 levels). The M8 summary file rl/measured_m8.json quotes W_rev 1.012 (5 cycles, from a different run whose log is not in the repo). Either way the sim plant has 3-8x more reversal hysteresis than the rig showed in its own identification test. The earlier 2/2 values were "assumed" and fitted in M10 to explain a PRED sim-vs-rig gap, which may have been caused by something else.
* Incident: running host/analyze_sysid.py with an --rev log OVERWRITES rl/measured.json and writes figures/M8; I did that once by accident, restored rl/measured.json with git checkout (it was unmodified in git) and removed figures/M8. No result used the overwritten file.
* Consequence: gate 1/1b oracle gains used an over-flawed plant and may be inflated. Gate 1c (below) re-runs on plants fitted to the rig's REV test.

## Gate 1c result (test seeds 700000-700199; code rl/m15_gate1c.py; raw results/M15/gate1c_test.txt, gate1c/test.npz; params rl/m15_gate1c_params.json; prereg + Amendment 3 committed before the run)
Paired diff (deg RMS) vs best classic baseline, plant C1 (backlash 0.85/deadband 0.425, fitted to REV W_rev 1.012), random / sine0.25:
* R_back (remove all play): +0.003 [-0.009,+0.017] / +0.143 worse -> **play is not a bottleneck on the rig-fitted plant**.
* R_dead (no dead time): -0.091 / +0.12. P_d (everything perfect except dead time, the ceiling for any feedback inner loop): **-0.113 [-0.191,-0.036] on random**, -0.504 on sine0.25. P (incl. dead): -0.153 / -0.753.
* C2 (W_rev 0.383) similar: P_d random -0.090.
* **Pre-registered decision: P_d random gain 0.113 < 0.15 bar -> actuator-compensation barrier KILLED as an ML candidate (backlash/lag/dead-time).** A backlash-inverse or learned backlash model has a ceiling of ~0 on the rig-fitted plant (R_back).
* Not predicted, found post hoc: removing the STATIC GAIN error (gain 1.26 -> 1.0) gives -0.372 [-0.435,-0.309] on random and -0.768 on sine0.25 on C1, and calibrating by the nominal 1.26 (A1cal) did NOT recover it (random worse +0.07) because the sim draws the true gain +-30 % per episode. Hypothesis for gate 3: either a genuinely valuable unknown gain (an IMU-based estimator would recover it) or an artefact of the coarse ff grid (ff in {0.25..1}: 0.75/1.26 is not reachable). Gate 3a (sim control, fixed plant, fine grid) is registered next.
* Predictions: P_d 0.05-0.20 on random: hit (0.113). sine0.25 R_gain dominant: hit.

## Gate 3a result (test seeds 800000-800199; code rl/m15_gate3a.py; raw results/M15/gate3a_test.txt; params rl/m15_gate3a_params.json; prereg committed before the run)
Fixed gain 1.26, plant C1, fine tuning grid, retuned both. G_cal - G_nocal: random **-0.064 [-0.079,-0.050]**, sine0.25 -0.151 [-0.167,-0.135], still -0.128. Bar (>= 0.15 on BOTH random and sine0.25) missed on random -> **B2 (gain calibration) KILLED**. Prediction hit (random 0.0-0.15, sine 0.1-0.4 hit). The -0.37 seen in gate 1c was mostly the coarse tuning grid + per-episode gain randomisation, i.e. an artefact I almost reported as a finding. Note: a retuned fixed-gain plant already reaches random RMS 1.33 (train 1.42) vs 1.64 for the randomised-gain plant.
* State: barriers killed so far in M15 by pre-registered gates: actuator compensation (1c), gain calibration (3a); velocity sensing (M14 2a). Remaining ceiling analysis: where does the ~1.3 deg random-path RMS come from?

## Gate 4a result (test seeds 900000-900199; code rl/m15_gate4a.py; raw results/M15/gate4a_test.txt; prereg committed before; baseline = G_cal params of gate 3a, T0 retuned on train seeds)
Oracle target state (true w, v, acc now) vs PI+PRED: random **-0.677 [-0.739,-0.619]** (1.291 -> 0.614), sine0.25 -0.666 [-0.699,-0.633], still -0.538. Prediction hit on random (0.4-1.0) and sine0.25 (0.5-1.0).
* Decision: bar 0.15 passed by a wide margin -> **B3 (target-state information) is the largest remaining barrier in the sim: ~50 % of the tracking error.** Actuator oracle 0.11, velocity oracle 0.09, target-state oracle 0.68.
* Caveats: oracle needs no camera at all (latency 100-170 ms, 7 fps, noise are gone), so the realisable share is unknown; the sim `random` family is a sum of 4 slow sines, i.e. very predictable, so an in-family learned predictor would flatter itself. Gate 4b is registered with disjoint train/test path families.

## Chu's suggestion (2026-12-22): "smoother tracking with no trade-off" also counts as breaking a barrier
Reasoning logged: filtering harder always buys smoothness at the price of lag, so smoothness is only a result relative to the classic error-vs-smoothness front. Gate-4b Amendment 4 therefore registers actuator-activity (mean |d cmd|, reversals/s) and a swept classic ABG front before the test run; a learned predictor must sit strictly below that front. Coordinator suggested the same. Registered before the 4b test (tuning of C and L on train families was already running; it does not touch smoothness).

## Chu: use the IMU (also to judge smoothness) - logged 2026-12-22
Coordinator point accepted: IMU gives the camera's own motion; room-frame target = IMU pan at exposure + pixel angle (already how every predictor gets w). Added (Amendment 5, before the 4b test): variants with raw IMU features (pan rate over 0.1/0.3 s, pan - w_last) for both learned models, and turntable-side smoothness (pan jerk RMS, pan reversals/s) alongside command-side. On the rig the 570 Hz IMU stream will give the same plus gyro high-frequency energy, because backlash makes command and real motion differ.
## Gate 4b train-family tuning (train seeds 400000-400023, families B,C; logs results/M15/gate4b_tuneC.log, _tuneL.log; params rl/m15_gate4b_params.json)
Objective (mean RMS over B,C): classic poly 1.321, classic ABG retuned 1.255 (=C), learned ridge 1.264, learned MLP 1.580. Open-loop val RMSE (random split, optimistic): ridge 1.75, MLP 1.44 deg vs 2.28 for "no prediction". Reading before the test: the learned predictors do not beat a retuned classic filter on their own training families; the MLP is worse closed-loop despite better open-loop RMSE (its prediction noise feeds the PI). Expect a negative ML result at the test; reported as such if so.

## Gate 4b result (held-out families, test seeds 1000000-1000199 per family; code rl/m15_pred.py, rl/m15_gate4b.py; raw results/M15/gate4b_test.txt, gate4b/test.npz; prereg + Amendments 4,5 committed before the run)
Closed-loop RMS (deg) A = shipped filter with gate-3a params (tuned on random+sine0.25), C = best classic tuned ONLY on train families B,C (OU random walk, stop-and-go), L = learned (trained and tuned on B,C only):
| family | A | C | L_ridge | L_mlp | L_ridge_imu |
|---|---|---|---|---|---|
| random (4 sines) | **1.255** | 2.078 | 2.074 | 2.683 | 2.167 |
| sine0.25 | **1.314** | 3.654 | 3.516 | 4.371 | 3.873 |
| D chirp | **4.456** | 7.531 | 6.438 | 12.25 | 6.876 |
| E fast stop-go | 5.847 | 5.047 | 5.019 | 4.703 | 5.066 |
| still | 0.842 | 0.677 | 0.661 | 1.125 | 0.750 |
* **Registered decision: L does not beat C on random (-0.005 [-0.037,+0.022]) and is 0.82 deg WORSE than A on random and 2.2 worse on sine0.25 -> learned predictor FAILS; C fails too. B3's realisable ML share is killed in the sim (as the pre-gate reading predicted).** The IMU-feature variants do not help (ridge_imu worse than ridge; mlp_imu unstable). No smoothness claim: L_ridge has lower actuator activity on random (0.283 vs A 0.397) but 0.8 deg worse error, i.e. it is just a smoother, laggier point; the registered Pareto test (classic front vs L at equal activity) is therefore moot, and the classic front itself (pareto_classic.json) was built from C's gamma=0 filter, which is a poor front on sinusoids (disclosed design flaw, not used for a claim).
* What it does show (secondary, not a claim): open-loop prediction error of L_ridge is lower than A on random (1.25 vs 1.40 deg) but closed-loop it is worse: prediction RMSE is not the control objective. And: NO fixed parameter set is good on every family: A is best on sine-like paths but 4.5-5.8 deg on chirp/stop-go; C/L (tuned on OU + stop-go) win on E and still but lose 1-2.4 deg on sines. A sign that the barrier is not prediction accuracy per se but **robustness across motion types without re-tuning**.
* Predictions: Q1 (C beats A 0.05-0.25 on random) miss (C far worse); Q2 miss (L far worse than A); Q3 (L worse than A on F_E) miss: L better than A on E; Q4 hit (ridge ~ best learned).
* Note on fairness: A was tuned in-family (random+sine0.25) and C/L out-of-family, per the registered protocol; this is why A wins there. Reading: a tuned prior matters more than a learned one.

## Gate 5 result (test seeds 1100000-1100199 per family; code rl/m15_gate5.py, Bank in rl/m15_pred.py; raw results/M15/gate5_test.txt; prereg committed before)
RMS (deg): single-config pooled-tuned S_ABG vs S_BANK vs per-family tuned T:
| family | T | S_ABG | S_BANK | BANK-ABG [95 % CI] |
|---|---|---|---|---|
| random | 1.224 | 1.262 | 1.325 | +0.063 [+0.038,+0.088] |
| sine0.25 | 1.173 | 1.325 | 1.691 | +0.365 [+0.346,+0.385] |
| D chirp | 2.847 | 3.978 | 2.499 | **-1.480** [-1.536,-1.422] |
| E fast stop-go | 4.464 | 5.598 | 5.881 | +0.283 [+0.106,+0.479] |
| B OU walk | 0.668 | 0.791 | 0.703 | -0.088 [-0.100,-0.076] |
| C stop-go | 2.099 | 2.306 | 2.138 | -0.169 [-0.204,-0.134] |
| still | 0.796 | 0.693 | 0.589 | -0.105 |
* **Registered decision: FAIL.** (i) beats S_ABG with CI<0 on only 3 of 6 families (needed 4); (ii) worse by > 0.05 on three (random, sine0.25, E); (iii) mean gain 0.17 >= 0.15 holds but is carried by the single chirp family. B4 is not a barrier broken. Predictions: P1 hit (S_ABG regret vs T >= 1 deg on D and E), P2 hit, P3 hit in the sense that no point reaches T everywhere (bank even beats T on D and still: T was tuned on 12 seeds with one filter structure).
* Partial, honestly stated: the multi-model bank is a real improvement on fast-changing motion (chirp -1.48 deg, 37 %) and on still (RMS and actuator activity both lower), but costs accuracy on clean sinusoids (+0.37). It is a trade-off, not a "no trade-off" result.
* Running tally of M15 barriers: actuator compensation (killed 1c), gain calibration (killed 3a), learned/out-of-family predictor (killed 4b), family-robust bank (killed 5). The one large number is the 4a oracle: knowing the target's true state would halve the error. Next: decompose that oracle (latency vs frame rate vs noise) to name the physical limit (gate 6, informational).

## Gate 6 result (informational; test seeds 1200000-1200199; code rl/m15_gate6.py; raw results/M15/gate6_test.txt; prereg committed before)
Paired RMS change vs base camera (retuned per variant), random / sine0.25 / C:
* noise0 (no centroid noise, no drops): -0.23 / -0.30 / -0.11
* lat0 (no hidden+proc+display latency): **-0.54 / -0.44 / -1.36**
* fps 50 (same latency): +0.86 / +2.08 / -0.59 -- NOT interpretable: the alpha-beta-gamma gains are per-frame and the grid does not scale them for dt = 20 ms, so the filter is mis-designed for 50 fps (flawed variant, disclosed; no frame-rate conclusion).
* all three: -0.65 / -0.33 / -1.91 (V_all 0.68 on random vs the 4a state oracle 0.61: within 0.07).
* Reading: camera LATENCY is the dominant physical limit (about 2x the noise effect on smooth paths, 10x on stop-go). Predictions: latency largest hit; noise <= 10 % of the gap MISS (noise 0.23 of 0.68 = 34 % on random); V_all within 0.15 of T0 hit; frame rate untested.
* Implication: nothing in the controller can remove the latency; only prediction (which the four failed gates tried) or hardware. The measured chain on the rig is hidden ~65 ms + processing ~50-70 ms + screen ~60 ms (M8).

## Rig check #1 (offline, existing rig data; coordinator/LESSON 3 reminder at 17:19Z) - prediction written BEFORE running
Rig data: results/M10/night (3 repeats, `random` path, PI 8/120 and shipped PI+PRED T5): PRED random RMS 1.62/1.92/1.76 (with IMU-vs-screen bias), 1.03/1.04/1.05 (bias removed, 'rms_nb'); PI 1.98/1.88/1.96 (rms), 1.74/1.79/1.86 (nb); still PRED rms_nb 0.07-0.14.
Prediction: the shipped controller (rl/pred_params.json, no calibration, bl 2) on the rig-fitted plant G of gates 3a-6 gives random PRED RMS in 0.9-1.7 deg (brackets rig nb 1.04 .. biased 1.9) while the old 2/2 plant gives >= 2.2 (the earlier gap that motivated M10's refit). PI (baselines.PI 8/120) on G: 1.5-2.5. If so the rig-fitted plant is a better simulator of this rig than the assumed one, supporting gates 1c-6 (all on G). If not, the sim claims need a caveat.
**Rig check #1 result, first pass (results/M15/rigcheck1.txt): prediction MISSED.** Sim `random` (4 sines, +-20 deg, <=0.4 Hz): PRED on G 1.95, on old 2/2 plant 2.18; PI on G 3.35 / old 4.50 (rig PI 1.9); sim `still` PRED on G 1.58 (rig 0.07-0.45). The sim is much harsher than the rig. Cause hypothesis found afterwards: the rig's `random` trial is a DIFFERENT path (host/target_paths.RandomPath: amp 15, max rate 40 deg/s, 6 sines <= 0.5 Hz, seed 1 in all repeats; sim random has peak 20 deg and 4 sines), plus the sim's still-dot hunting with the uncalibrated gain 1.26 under G. Second pass registered NOW before running: sim with the exact rig path (RandomPath amp 15 max_rate 40 seed 1 fmax 0.5), shipped controllers, plant G: PRED 0.9-1.5, PI 1.5-2.5.
**Rig check #1 result, second pass (exact rig path; results/M15/rigcheck1b.txt, code rl/m15_rigcheck1b.py): plant G reproduces the rig.** PI: sim 1.924 vs rig 1.98/1.88/1.96 (match within 3 %); PRED: sim 1.771 vs rig 1.62/1.92/1.76 with bias (match; the 0.9-1.5 prediction missed on the high side, PI 1.5-2.5 hit). The old 2/2 plant: PI 2.69 (40 % too high), PRED 1.52. So the rig-fitted plant G is the better simulator for the controller comparison, which supports gates 1c-6, but only on the rig's own path family and only at the aggregate-RMS level (still-dot behaviour of the sim is worse than the rig: PRED still 1.58 vs 0.1-0.45; the sim `still` rows are not trusted). Lesson logged: the first-pass "sim is too harsh" was a path-generator mismatch, not a plant error; always replay the rig's own path.

## Rig check #2 (latency causal test) - registered 2026-12-22 before any flash or run
Claim under test (gate 6): camera latency is the dominant limit. Intervention: firmware `LAT <ms>` (rl firmware/main/exercises/m9, commit "LAT command") delays the visibility of each new camera result by that many ms while capture_us is untouched, i.e. pure extra information latency; LAT 0 = identical to the M10 firmware path. Build: `idf.py -B build_m15 -DM9_BUILD=1` (built, not yet flashed).
Protocols docs/protocol_m15_lat{0,60,120}.json: PRED, KP 8 KI 120 DB 0.5, paths rand1/rand2 (RandomPath amp 15, max_rate 40, seeds 101/102), 30 s, discard 3 s. Session order to be randomised/ABA: lat0, lat60, lat120, lat0, lat60, lat120 (drift control).
Sim prediction (plant G, same paths, shipped PRED gains; results/M15/latency_sim_prediction_protocol.txt, committed before the run): RMS 1.96/1.80 at +0 ms, 2.82/2.61 at +60 ms, 4.72/4.52 at +120 ms (sd across plant draws ~1-2 deg).
Pre-registered rig criterion: median RMS rises with LAT: (+60) - (+0) >= 0.4 deg AND (+120) - (+60) >= 0.4 deg, same sign in both paths and in both repeats. Confirmed => latency dominance has a causal rig confirmation of at least half the sim slope. Otherwise the sim's latency sensitivity is overstated and gate 6 is downgraded. A LIMP event or a stalled/latched servo voids that trial (logged and redone, not dropped silently).
Rig hygiene: LIMP margin >= 2 deg; check pan range per run; no tape or glue; Chu is asked for one physical confirmation (laptop at D=250 mm, room light, USB) before the servo is powered by a flash.

## Rig check 2 result (rig_lat sessions s1..s6, order lat0,60,120,0,60,120; raw results/M15/rig_lat/; analysis results/M15/rig_lat/summary.txt, summary_driftcorrect.txt; 12 trials, 0 LIMP, all ACK LAT)
Plain RMS per trial (the registered metric) was dominated by the per-boot IMU-vs-screen offset (trial means -3.2 .. +1.4 deg), so the pipeline's own drift-corrected RMS (host/analyze_trials.py --drift-correct, rehome windows) is also reported; it was NOT the registered metric (disclosed).
Drift-corrected RMS (deg), two repeats:
| path | +0 ms | +60 ms | +120 ms |
|---|---|---|---|
| rand1 | 1.53, 1.99 (med 1.76) | 2.11, 1.97 (med 2.04) | 2.63, 2.87 (med 2.75) |
| rand2 | 1.18, 1.32 (med 1.25) | 1.57, 1.53 (med 1.55) | 1.96, 2.59 (med 2.27) |
Plain RMS (registered): rand1 med 2.52 / 2.27 / 2.70; rand2 1.42 / 1.83 / 2.84.
* **Registered criterion (+60 step >= 0.4 and +120-vs-+60 step >= 0.4, same sign in both paths and repeats): FAILED by letter** (plain RMS: rand1 +60 step -0.25; drift-corrected: +60 steps +0.28/+0.30 < 0.4, rand1 repeat 2 non-monotone 1.99 -> 1.97).
* What the rig does show: extra latency raises error monotonically in the medians, +0.3 deg at +60 ms and +0.7 at the next 60 ms (+1.0 deg, +57 %/+80 %, over +120 ms), 0 LIMP. Same direction as the sim, but **the sim overstates the sensitivity by about 3x** (sim +0.83 at +60, +2.8 at +120).
* Consequence: gate 6's "latency is the dominant limit" is supported in direction (rig-confirmed causal effect), but the sim's magnitude of what removing latency would buy (0.54 deg random) is probably ~3x too large; treat the real value as ~0.2-0.5 deg (convex slope). Not a broken barrier; a measured sensitivity curve (valuable as a paper figure). The sim's latency sensitivity needs recalibration before more sim claims about latency (open item).
* Rig parked: servo-off build (build_m9_off) flashed after the test.

## Smoothness report (on Chu's question, from recorded data; results/M15/smoothness_report.txt; summary section added)
No proper classic front exists (registered sweep ran but on a poor base filter; said plainly in SUMMARY). Findings: no learned predictor beats the classic on error+smoothness; the classic filter bank S_BANK beats the single pooled classic filter on error, command activity and turntable jerk together on B and still (CIs below 0), on error+jerk on C, trades off elsewhere. Not registered as a claim; lead for a future gate (register the claim, build a real front in the rig's operating region, measure rig IMU jerk).

## Gate 7 (proper smoothness test): precondition rig check FAILED, sim front not run (coordinator decision 17:58Z; prereg committed before; code rl/m15_rig_jerk.py, m15_rig_jerk2.py; raw results/M15/rig_jerk_check.txt, rig_jerk_check_pan_meas.txt)
Rig vs sim smoothness on the exact rig random paths (turntable jerk S3 = RMS pan second difference on a 20 ms grid; command activity S1 = mean |d cmd|):
| controller | rig S3 | sim S3 (true pan) | sim S3 (pan_meas = IMU log) | rig S1 | sim S1 |
|---|---|---|---|---|---|
| PRED (rig_lat LAT0, 4 trials) | 0.58-0.68 | 0.92-0.94 | 0.93-0.95 | 0.42-0.51 | 0.56-0.59 |
| PRED (M10 night, 3 trials) | 0.45-0.56 | same | same | 0.36-0.41 | same |
| PI 8/120 (M10 night) | 0.26-0.28 | 0.11-0.16 | 0.17-0.20 | 0.12 | 0.12-0.17 |
* Ordering PRED rougher than PI holds in both, but magnitudes disagree by more than the 30 % the prereg requires (sim PRED S3 60-110 % too high, sim PI S3 ~30-50 % too low, sim PRED command activity 20-60 % too high). **Registered consequence: the sim cannot be used as the front axis; no gate-7 sim front or candidate comparison is run or reported as evidence.** The sim's smoothness is not validated, so the gate-5 smoothness lead (bank) also stays unvalidated.
* The first-pass finding in SUMMARY (bank smoother on 3/7 families) therefore carries this extra caveat: smoothness numbers in the sim are off from the rig by up to ~2x for PRED-type controllers.
* Options (need a decision, none started): (A) recalibrate the sim's smoothness (why is sim PRED rougher: limit cycling with gain 1.26/play 0.85? fit against rig jerk), then run gate 7; cost: another calibration gate, ~1-2 h; (B) skip the sim and test on the rig: port the filter bank (C firmware) and measure rig IMU jerk vs shipped PRED on RR/S12/still with pre-registered rules; cost: firmware port + rig time; (C) park smoothness and do the end-to-end latency milestone first.

## Gate 8 started (rig filter-bank test): firmware `FILT n` (0 shipped, 1 bank, 2 beta/gamma x0.5) built and flashed (build_m15); C bank == Python Bank test passes (host/tests/test_m15_bank.py); smoke OK (ACK FILT 1, sine12 rms 1.87, no LIMP); 9 sessions in pre-drawn order [0,1,2,0,2,1,0,1,2] via results/M15/run_rig_filt.sh, committed before the run.

## Lessons from tonight's mistakes (standing rules, coordinator 18:03Z, Chu's request; effective now)
Mistakes: (1) `dead` override silently had no effect (no check that an override changed anything); (2) a 0.37 deg "gain" effect was a coarse tuning-grid artefact; (3) first sim-vs-rig check used a different random path than the rig's; (4) the smoothness Pareto front was built from a poor base filter; (5) registered rig metric (plain RMS) ignored the known per-boot IMU offset; (6) smoothness was first scored only after error had already decided; (7) sim smoothness was never validated against the rig before use; (8) analyze_sysid.py silently overwrote rl/measured.json.
Rules: R1 validate the sim on EACH metric (error, command activity, turntable jerk, latency sensitivity) against rig data before trusting it for that metric. R2 compare on identical paths and seeds (use the rig's own path generator and seeds). R3 tuning comparisons use a fine grid and fixed (not randomised) plant gains, and baselines get the same tuning effort as candidates. R4 report drift-corrected error as the primary rig metric and register it up front. R5 score every candidate on all objectives (accuracy AND smoothness) before dropping it. R6 after any override or config change, assert it took effect (e.g. print the value that is actually used). R7 never run a tool that writes to a tracked file without checking its outputs (analyze_sysid.py writes rl/measured.json and figures/M8). R8 a failed candidate triggers an audit hypothesis (was a bug responsible?), treated as a hypothesis not a certainty: if the audit flips a result it is rerun, if not that is itself evidence.

## Audit heads-up (coordinator 18:09Z; docs/AUDIT/AUDIT.md, commit 92641b1 on the Mac)
Sim PRED accepts only frames younger than 200 ms (baselines.py is_fresh, line ~121) while the firmware has no age test (control.c ~237); the sim PRED therefore acts on only ~77 % of ticks. Plausible cause of the ~3x latency-sensitivity overstatement (rig 2) and part of the smoothness mismatch (PRED sim S1/S3 too high). Consequences logged: (a) gates 1-6 and rig check 2 sim numbers are provisional until the audit thread reruns them with the fix; (b) smoothness recalibration of the sim is on hold; (c) gate 8 is rig-only and unaffected, except that its sim ratio predictions (bank_sim_prediction.txt, made with the 200 ms gate) are now suspect: the registered rig rules do not depend on them.

## Gate 8 result (rig: 9 sessions x 4 trials = 36 trials, 0 LIMP, all ACK; raw results/M15/rig_filt/, analysis results/M15/rig_filt/analysis.txt via host/m15_filt_analysis.py; rules and sim ratios committed before the run). Rig parked servo-off afterwards.
Paired vs shipped filter, same block, relative change (E drift-corrected RMS, S3 turntable jerk from the IMU pan, S1 command activity), 9 moving-path pairs (rand1, rand2, sine12 x 3 blocks):
* **BANK: lower E in 4/9, lower S3 in 4/9, lower S1 in 5/9; all three better in 3/9 (rule needed >= 8/9 with median >= 5 %). Medians: E +1.1 %, S3 +0.6 %, S1 -0.3 %. NO CLAIM.** Predictions: R1 (|delta| < 10 % on RR and S12) HIT on medians; R3 (no effect on still) MISSED: bank is worse on still on every block (E +20 %, +158 %, +288 %; S3 +18 %, +30 %, +29 %; the sim had predicted -37 % E: the sim still-dot behaviour is wrong in the direction as well as in size).
* **ABGsm (shipped filter with beta, gamma halved) is worse on random paths by ~60 % in E (+55..+71 %, 6/6) and also rougher (S3 +3..+22 %, S1 +19..+34 %); better on sine12 in E (-14..-29 %) but rougher (S3 up in 3/3 blocks... see table). Prediction R2 (E up > 15 % on RR) HIT. Lesson: "smoothing the filter" is not a smoothness knob on this rig: lag raises the correction effort, so classic filter smoothing buys neither error nor smoothness on random paths. This is the classic comparison point; the proper claim "no trade-off" needs a classic front that is not this one.
* So: no learned or bank method beat the shipped filter on rig error and smoothness; the gate-5 bank lead is NOT confirmed on the rig. Sim smoothness predictions failed on the rig again (still).
* Rig data kept for recalibration of the sim's smoothness (R1), on hold until the audit's freshness-gate fix lands (coordinator 18:09Z). Per-block variance is large (still-trial E 0.33-1.66) so 3 blocks cannot resolve < 10 % effects: the decision rule was deliberately strict.

## 2026-12-22 lesson (repeat miss): pre-flight every protocol path against the limits
Gate 10 (R7) block 1 aborted with a stall-LIMP because sine07 amp 18 left 2 deg of command headroom under the +-20 deg command clamp (S and L add lead/ff/bl on top of the target). Chu's standing rule (>= 2 deg peak margin, checked before running) had been applied to LIMP/pan in earlier gates but not to the command clamp, and I did not check new paths at all. Fix: results/AUDIT/run_rig_g10.sh now runs rl/audit_r7_preflight.py first and refuses to start on FAIL; sim and rig paths are built from one protocol JSON. Rule for every new path from now on: run the pre-flight before the first rig trial, and add rig-observed peak margin to the first block's stop rule. Details in docs/AUDIT/R7_PREREG.md amendments 2 and 3.
