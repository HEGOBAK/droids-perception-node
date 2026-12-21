# R6 / rig gate 9 pre-registration: retuned pooled classic (S) and learned MLP predictor (L) vs shipped PRED on the rig

Written before the firmware port is built and before any rig run. Hand-off thread: "Beat servo flaws with an IMU-trained network" (owns the rig). This file, the firmware port (`FILT 3` / `FILT 4`), protocols `docs/protocol_audit_g9_filt{0,3,4}.json` and `results/AUDIT/run_rig_g9.sh` are the whole gate.

## 1. Plain statement about the registered R4 rule, and why the bar here is S not T
The R4 rule (docs/AUDIT/R4_PREREG.md) compared the learned predictor with T, a classic filter tuned separately for each test family. **L_mlp failed that rule by its letter**: it beat T on the rig-like random family (-0.059 deg RMS, below the 0.10 required) and lost on sine0.25 (+0.256). That verdict stands and is not reversed here.
This gate uses a different bar: S, one classic filter tuned on the same data and mixture as L. Reason (written now, after seeing R4, so it is a post-hoc choice and the gate is therefore a fresh confirmatory test on the rig, never a re-scoring of the sim): a deployed controller cannot know the motion family in advance, so T is an oracle selection that no single firmware build can run, while S is the best classic that can. Against S, the sim says L_mlp is better on accuracy and smoothness together (R4 post-hoc table). That sim result is a lead only: sim smoothness failed rig validation in M15 gate 7 and the sim latency slope is ~2x steep. The rig decides.
Classic headroom is credited to classic: arm S is retuned from shipped PRED with the same ABG structure (alpha/beta/gamma, kp, ki, L0, lead, ff, bl) plus a 1/1.26 command calibration (`cal`) that the sim plant G assumes (rig gain evidence is ambiguous: 0.87-1.28, AUDIT F4). Any gain of S over shipped PRED is classic/sim-plant headroom, not ML. A gain of L over S is the only thing registered as an ML result.

## 2. Arms (same firmware, `FILT` command, PRED mode, DB 0.5, KP 8 KI 120 as in gate 8)
| arm | FILT | predictor | control params (kp ki L0 alpha beta gamma lead ff bl, cal) |
|---|---|---|---|
| A shipped PRED | 0 | alpha-beta-gamma | 3.5 10 0 0.7 0.7 0.1 0.025 0.75 2, cal 1 (rl/pred_params.json) |
| S pooled classic | 3 | alpha-beta-gamma | 5 40 -0.01 0.5 0.7 0.1 0.1 0.7 1, cal 1.26 |
| L learned MLP | 4 | 8-sample (w, t) history + horizon -> 15-64-64-1 ReLU MLP (results/AUDIT/r4/mlp.npz) | 2 80 -0.01 (ABG unused) 0.1 0.6 1, cal 1.26 |
Parameters are frozen from results/AUDIT/r4/params.json (tuned on sim train seeds only; no rig data was used). Not tuned on the rig, not retuned during the gate.

## 3. Sim predictions, written before the port (rl/audit_r6_sim_pred.py, results/AUDIT/r6_sim_prediction.json)
Plant G, firmware gate, rig_noise 0.2, the protocols' own paths, 100 plant draws, median RMS of true error (p10-p90), mean |d command| per tick, jerk = RMS second difference of the IMU pan on a 20 ms grid. Rig numbers will be drift-corrected RMS (analyze_trials --drift-correct) and the jerk script of rl/m15_rig_jerk2.py.
| cell | A shipped PRED: RMS (p10-p90) / act / jerk | S retuned pooled classic | L learned MLP |
|---|---|---|---|
| rand1 | 1.70 (1.43-2.82) / 0.55 / 0.85 | 1.07 (0.88-1.30) / 0.39 / 0.33 | 0.82 (0.67-0.97) / 0.24 / 0.22 |
| rand2 | 1.48 (1.22-2.74) / 0.49 / 0.83 | 0.84 (0.68-1.02) / 0.31 / 0.27 | 0.66 (0.54-0.85) / 0.20 / 0.21 |
| sine12 | 1.47 (1.20-2.42) / 0.50 / 0.79 | 0.81 (0.64-1.05) / 0.45 / 0.26 | 0.68 (0.51-0.88) / 0.30 / 0.23 |
| still6 | 1.11 (0.46-2.79) / 0.31 / 0.58 | 0.38 (0.25-0.56) / 0.03 / 0.14 | 0.31 (0.15-0.67) / 0.00 / 0.13 |
Known biases of these numbers: the sim's shipped-PRED jerk is 25-45 % above the rig's (gate 7: sim 0.92-0.95 vs rig 0.58-0.68), still6 is not rig-validated (sim 1.11 vs rig 0.56 for shipped), latency slope too steep. Predicted ranking (the claim to be tested): RMS L < S < A on the three moving paths; act and jerk L <= S < A; still6 RMS L <= S << A.

## 4. Design
6 blocks. Each block = three sessions (one per arm, each a reboot with `FILT <n>` sent), arm order a random permutation per block (seed 20261233, `results/AUDIT/run_rig_g9.sh`), each session = the four paths still6, sine12 (2 s ramp), rand1, rand2 (seeds 101, 102) in the protocol's shuffled order, 30 s, 3 s discarded, rehome 2 s, D 250 mm, dot level 0.5. 72 trials, about 1 h. Rig hygiene as gate 8 (servo-off build parked after; no tape or glue; LIMP margin: peak |pan| <= 20 deg per trial).

## 5. Hypotheses, metric, statistics (drift-corrected RMS of bearing - pan, per trial, paired within block and path)
* H0 (classic headroom): S < A on the 3 moving paths, 18 pairs, one-sided Wilcoxon, Holm over H0/H1.
* H1 (ML): L < S on the 3 moving paths, 18 pairs, one-sided Wilcoxon, Holm with H0.
* H2 (smoothness, registered secondary): paired medians of command activity (mean |d theta_cmd| per tick) and IMU turntable jerk for L vs S; L is "no rougher" if the upper end of the paired 95 % CI of (L-S)/S is <= +5 % on both.
* H3 (still dot, no-worse bar): on still6, the upper end of the paired 95 % bootstrap CI of (X - A) RMS must be <= +0.10 deg for X in {S, L}; failing H3 vetoes that arm whatever H0/H1 say. (M11b used the same +0.10 margin.)
Effect size to care about: 0.10 deg paired median on the moving paths (about 7 % of 1.5).

## 6. Decision rule
* ML claim ("a learned predictor beats the best classic on this rig"): H1 supported (Holm p < 0.05) AND H2 no rougher AND H3 for L. Anything less is reported as no ML gain, with the numbers.
* Classic claim: H0 supported AND H3 for S -> S (and the 1.26 calibration) is reported as classic headroom with its own effect size; it is NOT an ML result.
* If neither: the sim's predictions for the rig are wrong again, which is reported as such (sim cannot predict the rig past 0 ms moving paths).

## 7. Stop rule (the rig-smoke rule, applied to block 1)
After block 1 (12 trials) the thread stops and reports before blocks 2-6 if ANY of: a LIMP or a trial with peak |pan| > 20 deg; any trial with < 90 % valid frames (one rerun allowed, as M11); shipped PRED (arm A) drift-corrected RMS in block 1 outside [0.6x, 1.6x] of the sim median above in 2 or more of the 3 moving cells (the sim-vs-rig validation failed, so the sim's ranking cannot be trusted); arm L or S RMS in block 1 above 1.5x arm A's in 2 or more moving cells (a clearly broken port or a wrong gain). No arm is retuned and no trial is dropped after looking at results.

## 8. Port correctness (must pass before the rig is used; test in host/tests/test_audit_g9.py)
C == Python: the firmware MLP predictor equals rl/m15_pred.Learned on a random frame sequence incl. a gap (< 1e-2 deg), FILT 0/1/2 behaviour unchanged (existing tests pass), idf build passes.

## Amendment 1 (2026-12-22, before any rig data; requested by coordinator to match Chu's standing rule)
Section 7's shipped-PRED check is tightened from RMS in [0.6x, 1.6x] of sim to RMS in [0.7x, 1.3x] of the section-3 sim median AND p95 |error| within +-2 deg of the sim p95 for shipped PRED (rl/audit_r6_sim_p95.py -> results/AUDIT/r6_sim_p95.json: rand1 3.39, rand2 3.03, sine12 2.94 deg; same sim, 100 plant draws, computed before the run). A moving cell fails if it violates either; the stop triggers if 2 or more of the 3 moving cells fail (the "2 of 3" structure is kept, so this is tighter on thresholds, not on count). Nothing else changes. rig_g9_analyze.py `--block1` implements it and is verified on block-1 output before it is trusted.
