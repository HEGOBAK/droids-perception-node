# M11 results: M12 frozen session: learned error model h1 (supervised on real rig PRED logs; rl/runs/h1, id 0x360CD86A) as RL, and with online trust gain (RLA = ADAPT ON), vs PI+PRED. Pre-registered, written before any trial.

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 60, missing: 0.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PRED | 20 | 4.270 | 6.011 | 3.638 |
| RL | 20 | 1.752 | 3.453 | 3.147 |
| RLA | 20 | 4.273 | 6.008 | 3.965 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 15 | -0.002 [-0.303, +0.007] | 42.0 | 0.1651 | 0.3303 | not supported |
| H2: RLA < PRED | 15 | -0.000 [-0.003, +0.006] | 60.0 | 0.5110 | 0.5110 | not supported |

Test: exact. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PRED | RL | RLA |
|---|---|---|---|
| rand1 | 4.269 | 1.630 | 4.271 |
| rand2 | 4.347 | 2.561 | 4.347 |
| sine12 | 1.812 | 1.873 | 8.484 |
| still6 | 6.003 | 0.890 | 5.987 |
