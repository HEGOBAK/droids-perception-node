# M15 gate 1 - pre-registration (written and committed BEFORE any run of the new code)

Idea under test: the actuator (SG90 + turntable backlash, deadband, reversal gain 1.26, dead time, slew) is the bottleneck of PI+PRED (M14 gate 2a: a perfect velocity sensor gains <= 0.09 deg). Could a better actuator behaviour (e.g. an IMU-based inner loop / learned backlash model) help?
Gate 1 asks the ceiling question first: **how much would PI+PRED gain if the actuator were perfect?** If a perfect actuator does not help, no inner loop (classic or learned) can.

## Fixed in advance
* Sim: rl/sim.py, plant parameters rl/measured.json (ranges +-30 % as in M10-M14), controller rl/baselines.py PIPred with rl/pred_params.json (shipped PI+PRED). Unchanged.
* Variants (rl/m15_gate1.py). After build_rig the plant parameters are overridden:
  A   shipped PI+PRED, full plant (baseline).
  O0  PERFECT ACTUATOR, shipped controller gains but bl=0: gain=1, backlash=0, deadband=0, dead=0, tau=0.001 s, vmax=1e4 deg/s. Camera, display latency, IMU lag, the firmware 150 deg/s command slew limit (sim.limit) and path are unchanged.
  O1  as O0 but PIPred kp, ki, L0, alpha, beta, gamma, lead, ff re-tuned for the perfect plant (coordinate descent, 2 sweeps, train seeds only), bl=0. This stops the oracle being handicapped by gains tuned to the flawed plant.
  Single-flaw ablations (information only, not part of the decision): X_back (backlash=0, deadband=0, bl=0), X_dead (dead=0), X_gain (gain=1), X_lag (tau=0.001, vmax=1e4).
* Train seeds (for O1 tuning): 400000-400039. Test seeds: 500000-500199 (fresh: not used by M10-M14). Test is run once after O1 params are frozen and this file plus the code are committed.
* Paths: random, sine0.25 (decision); still, sine0.5 (reported; sine0.5 saturates the rig so it is not a decision path). 20 s episodes, RMS after 1 s, as baselines.run_episode. Paired by seed.
* Statistic: mean paired difference RMS(O) - RMS(A) in deg with 95 % bootstrap CI (10000 resamples over seeds).

## Predictions (written first)
Q1 O0 improves random by 0.1-0.6 deg and sine0.25 by 0.3-1.5 deg (camera delay and the unpredictable path remain).
Q2 O1 gains more than O0 by 0.0-0.3 deg on random.
Q3 Backlash+deadband is the single most valuable flaw to remove (X_back gain > each of X_dead, X_gain, X_lag) on random.
Q4 O0 and O1 do not hurt `still` by more than 0.05 deg.

## Decision rule (fixed now)
* PROCEED to gate 2 (does the IMU resolve the real backlash/deadband; are sim plant values right) only if O0 or O1 beats A on BOTH random and sine0.25 with CI entirely below 0 and mean improvement >= 0.15 deg RMS (about 10 % of the rig PRED RMS ~1.5 deg) on both.
* Otherwise KILL the actuator-compensation barrier and move to the next candidate barrier, declared before it is touched.
* Caveat fixed now: measured.json backlash (2 deg) is "NOT identified: assumed". A PROCEED is provisional until gate 2 identifies the plant from the IMU, and the oracle is then re-run with the identified plant (disclosed as a second run, not a replacement). A KILL stands only if it also holds for plant values at the pessimistic end of the measured range; gate 1 therefore also reports O0 with backlash=4 deg, deadband=2 deg in the baseline plant (sensitivity A4/O0_4), information only.
* Any later inner loop (classic or learned) must capture >= 50 % of the oracle gain on the rig to count; this is fixed here so it cannot be relaxed after seeing results.

## Amendment 1 (written after O1 tuning on train seeds, BEFORE any test-seed run; disclosed)
Observation on train seeds only: re-tuning the gains for the perfect plant moved the train objective 2.75 -> 1.48 (mean RMS of random+sine0.25). The shipped gains (T5) were chosen for rig stability margin, not minimum sim RMS, so "O1 vs A" would mix actuator gain with plain retuning. To isolate the actuator, a new baseline **A1** = flawed plant, same coordinate-descent grid, objective and train seeds as O1 (bl also searched in {0,1,2,3}) is added (logs: results/M15/gate1_train_O1.log, gate1_train_A1.log; params rl/m15_gate1_params.json).
**The decision rule is tightened accordingly: O1 must beat A1 (not A) on both random and sine0.25, CI entirely below 0, mean improvement >= 0.15 deg.** The original comparison vs A is also reported. Nothing else changes. Train objectives: O1 1.4815, A1 1.9380 (train seeds, so not evidence).

## Gate 1b (Amendment 2; written after seeing gate-1 test results, before any gate-1b run; disclosed as post-hoc follow-up, NOT a replacement of the gate-1 decision)
Gate-1 result is in docs/M15/LOG.md. It exposed (i) the `dead` override bug (rig.p change does not resize the command FIFO), (ii) un-retuned ablations are uninformative. Gate 1b fixes the override (rebuild cmd_fifo) and answers: **which actuator flaw is responsible for the O1-vs-A1 gain, once every variant is retuned?** That tells gate 2 what an inner loop must fix.
* Variants, each with its own coordinate-descent retune (same grid, objective, train seeds 400000-400039; bl searched in {0,1,2,3} wherever backlash/deadband remain): A1 (full plant), R_back (backlash=0, deadband=0), R_gain (gain=1), R_lag (tau=0.001, vmax=1e4), R_dead (dead=0, FIFO rebuilt), P (all perfect incl. dead=0).
* Test seeds (fresh) 600000-600199, paths random, sine0.25 (+ still reported), paired vs A1, same bootstrap.
* Predictions: R1 R_back is the largest single gain on random and sine0.25. R2 R_gain gain ~ 0 (a static scale is absorbed by retuning). R3 R_dead gain >= R_back gain (dead time of 46 ms is large vs the 135 ms camera period... ) - uncertain. R4 P gains >= 0.25 deg on random.
* Decision use: the flaw(s) with CI below 0 and >= 0.1 deg gain are the targets of gate 2/3. If only R_dead qualifies, the barrier is not addressable by an inner loop (dead time cannot be compensated by feedback; only by prediction, which PIPred already does) and the actuator-compensation candidate is KILLED.

## Gate 2 pre-registration (offline part; written before any sim-vs-rig replay; commit precedes the run)
Question: (2a) does the IMU resolve the hysteresis that matters, and (2b) is the sim plant (measured.json: gain 1.26, deadband 2, backlash 2, dead 46 ms) faithful to what the rig does when commanded?
Why: gate 1/1b oracle gains are only as good as the plant. The rig's own REV test (M8, results/M8/still-nomode-rev-20261220-115731.csv, ~26k samples at 100 Hz of recorded theta_cmd and IMU pan) measured a total reversal hysteresis W_rev = 1.01 deg, whereas the sim plant implies (deadband+backlash)/gain ~ 3 deg. Existing M8 data, no new rig time.
* 2a criterion: IMU resolves the effect if the IMU noise (std of pan differences over 10 ms during hold segments of the REV log, robust MAD-based) <= 0.1 deg (10 % of W_rev). Quantisation is also reported.
* 2b method: replay the recorded theta_cmd sequence (subsampled to the 50 Hz sim tick) through sim.Rig with the NOMINAL measured.json plant values (no domain randomisation), no sensor noise relevance (use rig.pan, then add nothing); estimate W_rev and gain with the same estimator as host/analyze_sysid.py rev() on both the rig trace and the sim trace (drift fitted on both).
* 2b criterion: the sim plant is "faithful" if |W_rev_sim - W_rev_rig| <= 0.3 deg and |gain_sim - gain_rig| <= 0.1. Prediction (written first): FAIL: W_rev_sim ~ 3 deg (2.5-3.5), gain matches (1.26 vs 1.28).
* If 2b fails: gate 1c re-runs the oracle (P, R_back, R_dead, R_gain vs A1, all retuned, fresh test seeds 700000-700199) on a plant whose deadband and backlash are re-fitted ONLY to reproduce the rig's W_rev and step responses (fit on M8 logs, not on tracking data), with the originally-assumed 2/2 plant as sensitivity. The actuator-compensation barrier is then KILLED if the perfect-actuator gain on random is < 0.15 deg with that plant (rule fixed now, same bar as gate 1).

## Gate 1c pre-registration (after gate 2 offline result; before any gate-1c run)
Plants (everything as measured.json except deadband and backlash, fitted ONLY to the rig REV test; sim W_rev = (deadband+backlash)/gain, checked by replay):
* C1 (primary, conservative = larger play): W_rev 1.012 (rl/measured_m8.json) -> deadband+backlash = 1.012*1.26 = 1.275 with the analyzer's convention backlash = 2/3, deadband = 1/3: backlash 0.85, deadband 0.425.
* C2 (sensitivity): W_rev 0.383 (log in repo) -> backlash 0.32, deadband 0.16.
* S0 (sensitivity): original assumed 2/2 plant = gates 1/1b (already run).
Variants (retuned per variant on train seeds 400000-400039, as 1b; bl searched {0..3} where play remains): A1c (flawed plant), R_back (play removed), R_gain (gain 1), R_dead, P (all perfect), **P_d (everything perfect EXCEPT dead time kept: the ceiling for any feedback inner loop, since feedback cannot remove dead time).**
Test seeds 700000-700199 (fresh), paths random, sine0.25, still. Paired vs A1c of the same plant, bootstrap 95 % CI as before.
Prediction (written first): on C1, P_d gains 0.05-0.20 deg on random (play 1.3 deg is small next to the ~1.5-2 deg tracking error), so the bar is likely missed on random; on sine0.25 R_gain dominates (static, a calibration not ML).
**Decision rule (fixed now):** the actuator-compensation barrier is KILLED for ML if on plant C1 P_d beats A1c by < 0.15 deg RMS on random OR the CI is not entirely below 0. If it survives on C1 but not on C2 it is reported as plant-dependent and the rig is the judge (gate 3: rig identification of play with a small-amplitude sweep; not before).
Even if the bar passes, "static gain" and "backlash inverse" are classic calibrations: a network only counts if it beats them.

## Amendment 3 (gate 1c; written after seeing gate-1c TRAIN logs only, before any gate-1c test run; disclosed)
Train log shows C1:R_gain (gain=1) far below A1c (1.27 vs 1.92). A static gain of 1.26 is absorbable by a one-line calibration (send command/1.26 at the servo-pulse stage) and by the feed-forward scale, but the tuning grid of A1c has no ff value that equals 0.75/1.26 and no calibration, so R_gain partly measures a grid artifact. A fair classic baseline is added: **A1cal = flawed plant, command divided by the NOMINAL measured gain 1.26 (the per-episode true gain is still randomised +-30 %), same grid/objective/seeds.** Implementation: cfg key `cal` (default 1.0, so gates 1/1b reproduce exactly), applied after the firmware limit stage: rig.step(theta/cal).
**Primary comparison for the decision becomes the best of {A1c, A1cal} on each path** (stricter for the oracle). The P_d decision rule is otherwise unchanged: P_d must beat that best classic baseline by >= 0.15 deg on random with CI below 0, on plant C1.
Gain is not constant on the rig (M8: 5 deg step 0.87, 15 deg step 1.00, REV 1.17-1.28), i.e. command->angle is a static NONLINEAR map. A fitted lookup table of that map (IMU labels, free) is therefore also a classic baseline for gate 3 and the place where a network could add something.

## Gate 3a pre-registration (next candidate barrier B2 = command->angle gain error; sim control; written after the gate-1c result, before any 3a run)
Gate 1c killed backlash/lag/dead-time compensation. It showed a large unplanned effect for the static gain (post-hoc hypothesis, so it must be re-tested, not believed). Two ways it could be fake: (i) the A1c tuning grid cannot reach ff = 0.75/1.26; (ii) the per-episode +-30 % gain randomisation makes "nominal calibration" unfair or unfairly bad. A real rig has ONE gain, which IMU data identifies.
* Plant G: C1 (backlash 0.85, deadband 0.425, other params randomised +-30 % as before) with gain FIXED at 1.26 (no randomisation). Variants, both retuned on train seeds 400000-400039 with a FINE grid (ff 0.3..1.0 step 0.05, kp {2,3.5,5,8,12,20,30}, ki {5,10,20,40,80,120}, other axes as GRID, bl {0..3}), 2 sweeps:
  G_nocal: command sent as is. G_cal: command divided by the exact gain 1.26 (what an IMU-identified calibration would do).
* Test seeds 800000-800199; random, sine0.25, still; paired difference G_cal - G_nocal, 95 % bootstrap CI.
* Decision rule: B2 is worth a rig experiment only if G_cal beats G_nocal by >= 0.15 deg on random AND sine0.25 with CI below 0. If it does not, the gain effect was a grid artefact and B2 is KILLED.
* Prediction (written first): the fine grid absorbs most of the gain: G_cal gain 0.0-0.15 on random (likely below the bar), 0.1-0.4 on sine0.25.
* Whatever happens, a static calibration is a classic fix, not ML. ML would be justified only if the map is nonlinear/hysteretic in a way a table cannot capture (gate 3b, rig identification).

## Gate 4a pre-registration (candidate barrier B3 = target-state information; oracle ceiling; written before any 4a run)
After M14 (velocity oracle: 0.09 deg) and M15 gates 1c/3a (actuator oracle: 0.11 deg; gain calibration: 0.06 deg) the remaining suspect is the information the controller has about the TARGET: 7 fps camera, 100+ ms latency, centroid noise, alpha-beta-gamma filter. Question: how much would PI+PRED gain if the filter knew the true target state (position, velocity, acceleration, exactly, now)?
* Plant G (C1, fixed gain 1.26, gate 3a), command calibrated by 1.26 (G_cal), fine grid as 3a. Baseline = G_cal params from 3a (rl/m15_gate3a_params.json), unchanged. Oracle T0 = same controller but (w, v, acc) at the current tick taken from the true path (analytic derivatives), retuned on train seeds 400000-400039 (fine grid, 2 sweeps, kp/ki/lead/ff/bl searched; alpha/beta/gamma/L0 unused).
* Test seeds 900000-900199; random (decision), sine0.25 (decision), still (reported). Paired bootstrap CI.
* Decision: if T0 beats baseline by < 0.15 deg on random, perception/prediction is not a barrier either; the sim-floor of this rig (~1.3 deg) is set by actuator+camera together and the project's honest ML claim is negative/ceiling-analytic. If >= 0.15 (CI<0) on BOTH, gate 4b tests whether any REALISABLE predictor (learned) captures >= 50 % of the T0 gain, under rules: trained only on motion families different from the test families, held-out families (incl. the rig screen paths) never trained on.
* Prediction (written first): T0 gains 0.4-1.0 deg on random (smooth sums of slow sines are very predictable, but any unmodelled actuator lag stays), 0.5-1.0 on sine0.25.
* Integrity caveat fixed now: the sim `random` path is a sum of 4 slow sines. A predictor trained on such sums would exploit the generator, not the world. Any gate-4b claim must use held-out path families (different generators, e.g. random-walk accelerations, stop-and-go, recorded rig screen paths) and be re-checked on the rig.

## Gate 4b pre-registration (realisable target-state predictors; written after the 4a result, before any predictor code is run)
Question: can a predictor that sees only what the ESP32 sees (frame stream: capture time, centroid, IMU pan; ~7 fps, 100-170 ms old) capture a useful share of the 0.68 deg oracle gain, and does a learned one beat the best classic one?
* Interface: replaces the alpha-beta-gamma filter inside PIPred (same PI, lead, ff, calibration 1.26, plant G of gate 3a). Candidates:
  A    ABG (shipped filter) with gate-3a G_cal parameters (baseline, already tuned, test unchanged).
  C    best CLASSIC predictor: local weighted polynomial regression on the last frames (window N in {6,8,12,16}, order {1,2,3}, forgetting {0.8,0.9,1.0}), plus ABG retuned with a finer filter grid; the better of the two on train seeds is "C". Tuned on train seeds 400000-400039 only.
  L    LEARNED predictor: sklearn MLPRegressor (and a Ridge linear FIR as ablation) on features = last K=8 frame samples (w_i - w_last, t_i - t_last) + horizon H = (now + lead - t_last); target = w(now+lead) - w_last (truth used ONLY as the label). Trained offline on streams logged from the sim.
* Path families: TRAIN the learned predictor and tune C only on families F_B (band-limited noise, cutoff 0.1-0.5 Hz, peak scaled to +-20 deg) and F_C (stop-and-go: cosine-eased moves between random waypoints, dwell 0.5-3 s, move 0.5-2 s). TEST families never used for training or tuning: sim `random` (4 slow sines), sim `sine0.25`, F_D chirp (0.1 to 0.6 Hz over 20 s), F_E stop-and-go with faster moves (0.25-0.6 s) outside the F_C range. Seeds: stream-generation 410000-410399, tuning 400000-400039, test 1000000-1000199 (per family).
* Open-loop check (informative): RMSE of predicted w(now+lead) vs truth on test streams, A vs C vs L.
* Closed-loop metric: RMS tracking error in the sim, paired by seed, bootstrap 95 % CI, as before.
* Decision rule (fixed now): L counts as a result in the sim if L beats C by CI entirely below 0 on `random` AND `sine0.25` AND L beats A by >= 0.15 deg on both; it must also not be worse than A by > 0.05 deg on F_D, F_E (held-out generalisation). If C beats A by >= 0.15 but L does not beat C: the finding is a classic predictor upgrade, not ML (reported as such). If neither: B3 realisable share is below the bar; killed as a sim result.
* Predictions (written first): Q1 C beats A by 0.05-0.25 deg on random. Q2 L (MLP) beats A by 0.1-0.4 on random/sine0.25 but is within +-0.1 of C. Q3 L is worse than A on F_E (extrapolation to faster moves). Q4 linear ridge ~ MLP on the smooth families.
* After a sim pass: gate 4c offline replay on REAL rig logs (host/replay_rig_inputs.py) with the screen bearing as truth; then the rig (firmware port, smoke first, rig is the judge).

## Amendment 4 to Gate 4b: smoothness / Pareto metric (registered before any gate-4b test run; suggested by Chu's "smoother with no trade-off" idea and the coordinator)
Rationale: "smoother" alone is cheap (filter harder, accept lag), so it only counts as a result if a method sits strictly BELOW the classic error-vs-smoothness front.
* Smoothness metrics from the servo command after the firmware limit: S1 = mean |d cmd| per 20 ms tick (deg, actuator activity), S2 = command reversals per second (steps with |d|>0.05 deg). Also `still` is added to the test families (jitter). Reported for A, C, L_ridge, L_mlp on every test family (rl/m15_gate4b.py test).
* Classic front: ABG with beta and gamma scaled by {0.25,0.5,0.75,1,1.5,2} (and lead 0 or tuned), other params = C (rl/m15_gate4b.py pareto, sweep seeds 420000-420039, random+sine0.25 pooled) -> results/M15/gate4b/pareto_classic.json.
* "No trade-off" claim (fixed now): a learned predictor L qualifies only if, on the test seeds, it has lower RMS than the classic front point of equal S1 (interpolated, CI via paired bootstrap on RMS at matched S1 = the classic point with S1 nearest to L's), on random AND sine0.25, i.e. better tracking AND no more actuator activity; or equal RMS with significantly lower S1 (>= 10 %). Otherwise L is just another point on the front.

## Amendment 5 to Gate 4b (IMU use; registered before the test run; code committed with it)
Chu: use the IMU, including to judge servo smoothness. (a) All predictors already work in the room frame (w = IMU pan at the exposure + pixel angle), which is how the camera's own motion is separated from the target's. (b) Added variants L_ridge_imu and L_mlp_imu whose inputs ALSO contain raw IMU quantities: pan - pan(0.1 s ago), pan - pan(0.3 s ago), pan - w_last (trained/tuned exactly like L_ridge/L_mlp; test unchanged). Classic C already uses the same IMU-derived w and the control loop uses pan; the fairness statement is that no variant sees anything the ESP32 lacks. (c) Smoothness also measured on the TURNTABLE: S3 = RMS of pan second difference (deg/tick^2, jerk proxy), S4 = pan reversals/s (steps with |d|>0.01 deg), from rig.pan (sim truth = what an ideal IMU sees; on the rig the IMU 570 Hz stream will be used and its gyro high-frequency energy added). The command-side S1, S2 remain. The Pareto/no-trade-off rule of Amendment 4 is evaluated on S1 and, as a second claim, on S3.
