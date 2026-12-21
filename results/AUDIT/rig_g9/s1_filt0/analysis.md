# M11 results: AUDIT gate 9 (docs/AUDIT/R6_PREREG.md): FILT 0

Metric: **rms** of bearing − pan (deg), first 3 s of each trial discarded, pilot blocks excluded, drift correction on. Trials analysed: 4, missing: 0.

## Per controller (all paths, main blocks)

| controller | trials | median RMS | median p95 | mean RMS |
|---|---|---|---|---|
| PRED | 4 | 1.336 | 2.673 | 1.249 |

## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)

| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |
|---|---|---|---|---|---|---|
| H1: RL < PRED | 0 | +nan [+nan, +nan] | nan | 1.0000 | 1.0000 | not supported |
| H2: PRED < PID | 0 | +nan [+nan, +nan] | nan | 1.0000 | 1.0000 | not supported |

Test: no non-zero pairs. Paired diff = rms(better) − rms(than): negative = 'better' tracks better.

## Per path (descriptive, median rms)

| path | PRED |
|---|---|
| rand1 | 1.404 |
| rand2 | 1.269 |
| sine12 | 1.574 |
| still6 | 0.749 |
