# M11 results: M11b residual RL on PI+PRED vs PI+PRED (pre-registered, written before any trial)

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 48, missing: 0.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PRED | 24 | 1.487 | 2.900 | 1.350 |
| RL | 24 | 1.598 | 3.251 | 1.479 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 18 | +0.158 [+0.012, +0.290] | 132.0 | 0.9808 | 0.9808 | not supported |

Test: exact. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PRED | RL |
|---|---|---|
| rand1 | 1.592 | 1.638 |
| rand2 | 1.490 | 1.765 |
| sine12 | 1.520 | 1.788 |
| still6 | 0.561 | 0.819 |
