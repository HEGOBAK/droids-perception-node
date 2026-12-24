# R10 pre-registration (written before any real training or any scored evaluation): fair simulator retest of the RL assist

Branch `claude/project-thread-4q2pmc`, from `audit-fixes-pre-retest` @ b9c0dde. Simulator only. No rig, no flashing, no servo. A result here is a **sim result**, never a hardware result.
The only runs done before this file: one 200k-step smoke run (18 s, val RMS 4.0, not evidence, thrown away) and the sim-vs-rig reproduction below.

## 0. Sim check I re-ran before training (coordinator asked for it)
`rl/audit_plant_validate.py 100` (100 paired draws, shipped PRED, firmware gate, rig medians). FIT plant error vs rig, rand1 +0/+60/+120: -8 / +10 / +28 %; rand2: +10 / +20 / +29 %; sine12 -8 %; still6 -2 %. NEW-DEFAULT draw: -15 / +26 / +27; +6 / +43 / +21; +17; -21. **Matches R9 section 3b (rand2@120 +29 vs +27 there; everything else equal).** Jerk S3 0.88 / 0.84 vs rig 0.60 / 0.63 (+40 %), activity S1 0.62 / 0.56 vs rig 0.50 / 0.45 (+25 %): unvalidated, as reported.
Consequence for claims: the sim supports **tracking error only**. Jerk and command activity are reported for every arm as unvalidated and are NOT part of any win. The sim over-predicts error at +120 ms by ~28 % for the classic arm; the sim could favour or hurt a learned arm there, which is why a win needs every plant below (section 3).

## 1. Arms (all scored on identical paths, plants and seeds, paired)
- **PI**: M5 PI, reference only.
- **A**: shipped PRED (`rl/pred_params.json`), reference only.
- **S**: retuned classic from gates 9-11 (`results/AUDIT/r4/params.json["S"]`, cal 1.26), reference.
- **BAR**: the retuned predictor on THIS sim, produced by section 2 and frozen (file `rl/bar_params.json`, committed before any RL training). This is the bar the RL arm must beat.
- **RL**: gated assist on top of BAR, not a standalone controller: `ResidualEnv(base="pipred")` with the BAR parameters, residual `res_max` 3 deg, `rate_max` 0.5 deg/tick, `err_gate` (0.5, 1.5) (residual scaled by the 0.3 s EMA of |predicted error|), reward `sq`, `--fit` ranges (section 3). One configuration, fixed now. Nothing is tuned between seeds or after seeing test numbers.

## 2. Retuning the bar (fixed PI gains, fine grid, all metrics scored)
- PI gains fixed at S's (kp 5, ki 40) and cal 1.26 (command / cal at the servo stage; 1.26 = rig gain). `rl/retest_bar_tune.py` runs coordinate-descent passes over a **fine** grid of the other PIPred parameters (L0 step 0.005 in [-0.03, 0.03]; alpha, beta step 0.05 in [0.3, 1.0]; gamma step 0.05 in [0, 0.3]; lead step 0.025 in [0, 0.2]; ff step 0.05 in [0.4, 0.9]; bl in {0, 0.5, 1, 1.5, 2}) until a full pass changes nothing, from three starts (A, S, T_R from r4/params.json). Objective: mean RMS over the TRAIN-mixture paths (still, sine 0.1/0.25/0.5, random) x the `--fit` plant distribution, tuning seeds 100000-100119, the same seeds for every candidate. Scored on all four metrics (error, jerk S3, command activity S1, still-dot RMS); the pick is by error alone, subject to still RMS not worse than S by more than 0.05 deg; every candidate row is written to `results/R10/bar_tune.csv`, none is dropped.
- A coarse-grid winner cannot count: the bar is reported with the best-of-fine-grid margin over S and over A on the tuning seeds, and the margin is re-checked on separate validation seeds (200000-200119). If BAR is not better than S on validation seeds, BAR = S.

## 3. Plants, paths, seeds
- **Training randomisation** (`train.py --fit`): backlash 0.3-1.8, deadband 0.2-1.0 (so the deadband:backlash split varies), gain 1.0-1.4, rig_noise 0.1-0.4, and WIDE spreads for delay (hidden, proc, disp), placement, hfov. Training path families are `sim.PATHS` families (still, sine 0.1/0.25/0.5, random).
- **Fixed evaluation plants** (every arm, every seed; override on the sampled rig, same draw seed for all arms): P1 FIT (db 0.46, bl 0.92, gain 1.26, noise 0.1); P2 DB_HEAVY (0.92 / 0.46); P3 BL_HEAVY (0.23 / 1.38 at equal sum); P4 FIT with rig_noise 0.3; P5 FIT +60 ms proc; P6 FIT +120 ms proc.
- **Evaluation paths** (pass rule uses 3 moving + 1 still): rand1, rand2 (RandomPath 15/40, seeds 101/102, fmax 0.5), sine12 (0.25 Hz amp 12, ramped), still6. These are rig-style paths in the training families (honest: the families are shared, the instances and seeds are not). **Out-of-family (never a training family, reported only, not in the pass rule because the sim is unvalidated there):** triangle (amp 15, 0.125 Hz), HoldMovePath (amp 15, seed 7, move 1.5 s), sine 0.8 Hz amp 8. (Correction written before any scoring: `sim.make_path` trains sines at 0.05-0.6 Hz, amp 5-22, so 0.07 and 0.40 Hz would NOT have been out-of-family.)
- **Seeds:** training seeds 0, 1, 2, 3, 4 (5 seeds, fixed now, cheap on this Mac); all reported. Checkpoint choice inside `train.py` by validation seeds 200000+. Test seeds 300000-300199, 200 paired draws per (plant, path); never used for tuning, selection or checkpoint choice; evaluation script run once per arm set.

## 4. Metrics
Primary: per-episode RMS of true |error| after the first 3 s (`audit_r1.ep` convention), and its `nomean` variant (episode mean removed) next to it. Secondary, reported for every arm and flagged UNVALIDATED: turntable jerk S3, command activity S1, travel ratio (path length of command, RL / BAR). Still dot: still6 RMS RL - BAR.

## 5. Pass rule (all must hold; otherwise the result is NO)
1. For each of the 6 plants, pooled paired RL - BAR difference over rand1, rand2, sine12 (mean of per-draw RMS differences, bootstrap 95 % CI): mean <= -0.10 deg **and** CI upper < 0.
2. Condition 1 holds for every one of the 5 seeds separately (not for the seed mean only). A split result (some seeds yes, some no) is reported as such and is NO.
3. Each of rand1, rand2, sine12 has the right sign (mean < 0) on each of the 6 plants for the seed-mean model.
4. Still-dot veto: RL - BAR on still6, upper CI <= +0.10 on every plant (seed mean).
5. Travel ratio <= 1.5.
Jerk and command activity do not enter the rule. A pass is "sim-only: RL assist beats the retuned classic on tracking error under the stated plants"; it is not a hardware claim and would need a rig gate.

## 6. If RL loses or ties
That is the result, written up with all seeds and all plants. The setup is not changed to chase a win. Allowed after this file is committed: fixing a crash/bug and rerunning the identical configuration (logged); anything else is a new pre-registration with its own seeds, and the old numbers stay in the log.

## 7. Dead ends and deviations
Logged in the research log (`MY_WORKLOG.md`) as they happen, including failed runs. Host-side tests: 3 failures in `host/tests/test_target_screen.py` (pygame/telemetry timing, `telemetry.encode_obs` missing) are unrelated to the sim and RL code; `rl/tests` and the rest pass (51 passed).

## 8. Log (appended as steps happen; pre-registration text above is unchanged except the one labelled correction in section 3)
- **Bar tuned** (`rl/retest_bar_tune.py 120`, 3:47 min, `results/R10/bar_tune.csv` holds every candidate with error, jerk, activity). Tuning seeds 100000-100119, validation seeds 200000-200119, `--fit` plants x TRAIN path mixture, fixed PI kp 5 / ki 40, cal 1.26. Starts and results (val RMS): A-start -> 2.657, S-start -> 2.653, T_R-start -> **2.641**; untuned S 2.868, untuned A 3.317. The three tuned results are within 0.6 % of each other, so the fine grid finds one flat basin, not a sharp winner; BAR = the T_R-start result (L0 -0.005, alpha 0.8, beta 0.45, gamma 0.15, lead 0.125, ff 0.6, bl 0.5) -> `rl/bar_params.json`, frozen here. The tuning gain over the shipped PRED on the sim is large (3.32 -> 2.64), so the bar is much stronger than the arm RL was compared with in M11-M12.
- Code added for the retest (no plant change): `ResidualEnv(cal=...)` (command / cal at the servo stage, default 1.0 = unchanged), `train.py --pred FILE --cal X`, `rl/retest_common.py` (one paired harness for every arm), `rl/retest_bar_tune.py`.
- Training command (5 seeds, 1.2 M steps each, identical config): `python train_seeds.py r10 --seeds 5 -- --base pipred --pred bar_params.json --cal 1.26 --res-max 3 --rate-max 0.5 --err-gate 0.5 1.5`.
- **Amendment 1 (written after training had started, before any real evaluation; training outputs not looked at beyond validation lines):** while smoke-testing the eval harness on 2 test draws (seeds 300000-300001, partial s0 checkpoint, N=2, discarded, no decision taken from it) I saw that fixed S can beat the new BAR on some plants (noise 0.3, +60/+120 ms). The bar the RL arm must beat is therefore, per plant, the stronger of S and BAR (lower pooled mean on rand1/rand2/sine12 over the test draws). This only makes the rule harder for RL. The RL arm is still trained on top of BAR. The harness check on test seeds is disclosed here; the full evaluation is the first scored one.
