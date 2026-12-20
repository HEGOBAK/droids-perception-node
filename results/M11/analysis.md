# M11 results: M11 hardware comparison (pre-registered, written before any trial)

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 72, missing: 0.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PID | 24 | 3.098 | 5.982 | 3.133 |
| PRED | 24 | 1.826 | 3.610 | 2.203 |
| RL | 24 | 2.086 | 3.430 | 2.142 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 18 | +0.214 [-0.124, +0.390] | 100.0 | 0.7387 | 0.7387 | not supported |
| H2: PRED < PID | 18 | -1.557 [-2.805, -1.444] | 24.0 | 0.0028 | 0.0056 | **supported** |

Test: exact. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PID | PRED | RL |
|---|---|---|---|
| rand1 | 3.191 | 1.749 | 1.707 |
| rand2 | 2.893 | 1.446 | 1.660 |
| sine15 | 5.260 | 1.969 | 2.650 |
| still8 | 1.245 | 1.087 | 2.299 |
