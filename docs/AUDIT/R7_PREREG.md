# R7 / rig gate 10 pre-registration (written 2026-12-22, before any gate-10 rig data)

Purpose: confirmatory replication of gate 9 (L = MLP predictor beat S = retuned pooled classic on 18 in-family pairs, median -0.165 deg; coordinator decision 19:43Z). Gate 9's bar was post-hoc-ish and its paths were in the MLP's training families, so this gate (i) replicates on fresh seeds of the same families and (ii) tests families the MLP never saw.

## Frozen arms (no retuning, no retraining, no parameter change)
FILT 0 = A shipped PRED, FILT 3 = S retuned pooled classic (cal 1.26), FILT 4 = L MLP. Firmware = the gate-9 binary: firmware/build_g9/hello_world.bin, sha256 prefix e35d185eb96378f3; `git diff e095d68 -- firmware/main` is empty (checked). Controller sends identical to gate 9 (KP 8, KI 120, DB 0.5, FILT n, ZERO). The MLP weights are results/AUDIT/r4/mlp.npz (trained on families R = rig RandomPath fmax 0.5, S = single sine freq U(0.1,0.4) amp U(8,20), Z = still).

## Paths (30 s, 3 s discarded, 2 s rehome, D 250 mm, dot level 0.5; protocols docs/protocol_audit_g10_filt{0,3,4}.json, master_seed 20261251)
In-family (IF), fresh seeds / parameters: sine30 (sine 0.3 Hz, amp 14, ramp 2), rand3 (RandomPath 15/40, seed 301), rand4 (seed 302). Still: still4 (bearing -5, ramp 2).
Out-of-family (OOF), absent from the MLP's training: tri20 (triangle wave, amp 10, 0.2 Hz, ramp 2; new host path `triangle`, constant |rate| 8 deg/s, instant rate flips), hm1/hm2 (hold-and-move: holds of 2-4 s then 1.5 s smoothstep moves between levels U(-10,10), seeds 501/502; new host path `holdmove`), sine07 (sine 0.07 Hz, amp 18, ramp 2; slower than the training sine range, though R contains components down to 0.05 Hz, so this is the weakest OOF member and is reported, not treated as pure OOF).
Design note (disclosed): a first draft of the OOF set used faster paths (sine 0.6 Hz, random fmax 0.9, triangle 0.35 Hz). The sim (sim only, no rig) showed all arms failing to track them (RMS 2-6 deg, error about equal to signal, beyond the plant's bandwidth), so they were replaced before any rig run by the set above. No rig data existed for either set.
Block design: 5 blocks x 3 sessions (one per arm, a reboot each), arm order per block from numpy default_rng(20261251): 3 0 4 | 0 3 4 | 0 3 4 | 0 4 3 | 0 4 3 (script results/AUDIT/run_rig_g10.sh). 15 sessions x 8 trials = 120 trials, about 75 min.

## Sim predictions (rl/audit_r7_sim_pred.py -> results/AUDIT/r7_sim_prediction.json; plant G, fw gate, rig_noise 0.2, 100 plant draws; written before any rig run). Median RMS A / S / L:
still4 1.09 / 0.38 / 0.31; sine30 1.94 / 1.00 / 0.69; rand3 1.47 / 0.87 / 0.70; rand4 1.76 / 1.20 / 0.93; sine07 1.22 / 0.78 / 0.64; tri20 1.68 / 1.64 / 1.59; hm1 1.38 / 0.66 / 0.71; hm2 1.34 / 0.59 / 0.64.
So the sim predicts L < S on IF (about -0.2 to -0.3), small L < S on sine07 and tri20 (-0.15, -0.05), and L WORSE than S on hold-and-move (+0.05). Gate 9 showed the rig ranking holds but magnitudes are about half to a third of the sim's, so expect smaller gaps. No OOF prediction is strong; an OOF failure of L is a live outcome and will be reported as such.

## Hypotheses (paired by block x path; one-sided exact Wilcoxon on RMS differences, drift-corrected RMS, analyzer rig_g10_analyze.py)
* H1_IF: L < S on {sine30, rand3, rand4}, 15 blocks x 3 = 15... precisely 5 blocks x 3 paths = 15 pairs. Supported if Wilcoxon p < 0.05 (Holm with H0_IF over 2) AND the 95 % bootstrap CI of the mean paired difference is < 0.
* H1_OOF: L < S on {sine07, tri20, hm1, hm2}, 20 pairs, same criterion. Reported per family as descriptive medians; a per-family claim is not made (n = 5).
* H0 (S < A) for each group, as gate 9.
* H2 smoothness, per group: L is "no rougher" than S if the upper end of the paired 95 % CI of (L-S)/S is <= +5 % on BOTH command activity and IMU jerk.
* H3 still4: upper end of paired CI of (X - A) RMS <= +0.10 deg for X in {S, L}; failing vetoes that arm.
Claims: "ML replicates in-family" = H1_IF + H2_IF + H3(L). "ML generalizes out-of-family" = H1_OOF + H2_OOF + H3(L). They are reported separately; replication without generalization is stated as such. Anything less is no claim, with numbers.

## Stop rule (block 1 = sessions 1-3, 24 trials; thread stops and reports before blocks 2-5 if ANY)
LIMP or peak |pan| > 20 deg in any trial; a trial with < 90 % valid frames (one rerun allowed); shipped PRED (A) RMS outside [0.7x, 1.3x] of the sim median, or p95 |err| more than 2 deg from the sim p95, in 2 or more of the 3 IF moving cells (OOF cells excluded from the stop rule because the sim is unvalidated off-family; their ratios are reported); S or L RMS above 1.5x A in 2 or more IF cells. No arm is retuned and no trial is dropped after looking at results. p95 comparison uses the sim p95 in r7_sim_prediction.json.
Hygiene: park servo-off after the run (build_m9_off), no tape or glue, all data committed.

## Amendment 1 (2026-12-22, committed while session 1 was starting, before any gate-10 trial finished)
The sha256 prefix e35d185eb96378f3 above was taken from firmware/build_g9 before `idf.py -B build_g9 -DM9_BUILD=1 flash`. That command rebuilt the binary (ESP-IDF embeds the build date/time), giving sha256 prefix 2052ec5159da5125. `git diff e095d68 -- firmware/main` is empty, so the source is identical; only the embedded timestamp differs. The "frozen" claim is therefore source-level, not byte-level. The same happened for the gate-9 flash. The block-1 stop rule (shipped PRED vs sim) remains the functional check.
Also: the H1_IF line above has a drafting slip ("15 blocks x 3 = 15... precisely"): the count is 5 blocks x 3 paths = 15 pairs, as stated after it.

## Amendment 2 (2026-12-22, after an aborted block 1; no analysis of its data was done)
Block 1 was started with the Amendment-1 protocol. In sessions 1 (FILT 3) and 3 (FILT 4) the firmware latched LIMP (stall) on sine07 (0.07 Hz, amp 18): the S and L commands reached the +-20 deg command limit (control.c LIMIT_DEG) near the sine peak while the pan rate was below 3 deg/s for 1 s, which the firmware reads as a stall (control.c:302-304). Shipped PRED (session 2) completed that path with a peak command of 17.6. Cause: my path design left only 2 deg of command headroom; gate 9 used paths of amp <= 15 with lower command peaks. This is a design error, not a controller failure, but a LIMP is a registered stop condition, so the run stopped there and the servo was parked.
Changes (all before any gate-10 result was analysed; the aborted data is kept unanalysed in results/AUDIT/rig_g10_aborted/ with its logs):
1. sine07 amplitude 18 -> 10 (peak command headroom). The sim predictions for sine07 were re-run: A 1.20 / S 0.60 / L 0.67 (L now predicted slightly WORSE than S; other cells unchanged, checked cell-by-cell against the previous file).
2. The whole gate restarts from session 1 with the new protocols (protocol hash changes); nothing from the aborted run enters the analysis. Note in the aborted run hm2 also reached a clamped command of 20.0 for S and L (no stall); hm2 is kept unchanged, and the analysis will report each arm's fraction of clamped commands per path so a clamping confound is visible.
