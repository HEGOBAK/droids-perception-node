# M11 results: M12 frozen session: learned error model h1 (supervised on real rig PRED logs; rl/runs/h1, id 0x360CD86A) as RL, and with online trust gain (RLA = ADAPT ON), vs PI+PRED. Pre-registered, written before any trial.

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 24, missing: 36.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PRED | 8 | 1.492 | 2.900 | 1.316 |
| RL | 8 | 1.499 | 2.998 | 1.233 |
| RLA | 8 | 1.516 | 2.981 | 1.251 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 6 | -0.094 [-0.305, +0.149] | 6.0 | 0.2188 | 0.4375 | not supported |
| H2: RLA < PRED | 6 | -0.105 [-0.360, +0.255] | 8.0 | 0.3438 | 0.4375 | not supported |

Test: exact. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PRED | RL | RLA |
|---|---|---|---|
| rand1 | 1.824 | 1.611 | 1.551 |
| rand2 | 1.459 | 1.472 | 1.417 |
| sine12 | 1.619 | 1.568 | 1.723 |
| still6 | 0.361 | 0.279 | 0.311 |

## Notes

- Missing trials (not run or aborted): B03-sine12-RL.csv, B03-sine12-PRED.csv, B03-still6-RL.csv, B03-rand1-RL.csv, B03-rand2-RL.csv, B03-rand2-RLA.csv, B03-rand1-RLA.csv, B03-still6-RLA.csv, B03-rand2-PRED.csv, B03-rand1-PRED.csv, B03-sine12-RLA.csv, B03-still6-PRED.csv, B04-rand2-RL.csv, B04-sine12-RLA.csv, B04-rand2-PRED.csv, B04-rand1-RL.csv, B04-still6-RL.csv, B04-sine12-RL.csv, B04-sine12-PRED.csv, B04-rand1-PRED.csv, B04-rand2-RLA.csv, B04-still6-PRED.csv, B04-still6-RLA.csv, B04-rand1-RLA.csv, B05-rand1-RL.csv, B05-sine12-PRED.csv, B05-rand2-RL.csv, B05-rand1-RLA.csv, B05-sine12-RL.csv, B05-rand2-RLA.csv, B05-rand1-PRED.csv, B05-still6-PRED.csv, B05-rand2-PRED.csv, B05-still6-RLA.csv, B05-still6-RL.csv, B05-sine12-RLA.csv
