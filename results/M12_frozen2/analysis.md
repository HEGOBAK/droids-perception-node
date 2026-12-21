# M11 results: M12 frozen session RERUN (new seed; the first attempt, results/M12_frozen, was voided at block 3 by a covered dot display): learned error model h1 (supervised on real rig PRED logs; rl/runs/h1, id 0x360CD86A) as RL, and with online trust gain (RLA = ADAPT ON), vs PI+PRED. Pre-registered, written before any trial.

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 60, missing: 0.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PRED | 20 | 1.465 | 2.810 | 1.218 |
| RL | 20 | 1.424 | 2.637 | 1.351 |
| RLA | 20 | 1.462 | 2.861 | 1.309 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 15 | -0.005 [-0.116, +0.075] | 48.0 | 0.2622 | 0.5245 | not supported |
| H2: RLA < PRED | 15 | +0.025 [-0.116, +0.139] | 67.0 | 0.6606 | 0.6606 | not supported |

Test: exact. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PRED | RL | RLA |
|---|---|---|---|
| rand1 | 1.593 | 1.482 | 1.544 |
| rand2 | 1.356 | 1.309 | 1.310 |
| sine12 | 1.570 | 1.671 | 1.602 |
| still6 | 0.290 | 0.968 | 0.694 |
