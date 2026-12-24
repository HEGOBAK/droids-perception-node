# Rescoring under four zero-point rules (AUDIT 2026-12-24)

Same hypotheses, same pairs, same tests as the pre-registered analysis (one-sided Wilcoxon, Holm, bootstrap CI of the median paired difference). Cells are `RMS(better) - RMS(than)` in deg: negative = the first controller is better. The `prereg` column reproduces the original write-ups.

`quiet` = zero line only from windows with pan peak-to-peak <= 0.5 deg (threshold fixed before looking at tests). All of quiet / nomean / detr are post hoc.

## results/M11  (M11 hardware comparison (pre-registered, written before any trial))

Zero-point windows (last 1 s of re-home / done, dot at 0): 144 windows in 72 trials; pan moved > 1.0 deg inside the window in **97 (67 %)**, > 0.5 deg in 100 (69 %); median window peak-to-peak 3.15 deg.

| hypothesis | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| H1: RL - PRED | +0.708 [+0.498, +1.120] (n=18, p_holm 0.999) | +0.214 [-0.124, +0.390] (n=18, p_holm 0.739) | +0.631 [+0.602, +0.659] (n=2, p_holm 1.000) | +0.308 [+0.150, +0.595] (n=18, p_holm 1.000) | +0.332 [+0.173, +0.571] (n=18, p_holm 1.000) |
| H2: PRED - PID | -1.704 [-2.936, -1.332] (n=18, p_holm 0.000) | -1.557 [-2.805, -1.444] (n=18, p_holm 0.006) | -1.625 [-2.754, -1.496] (n=6, p_holm 0.031) | -1.662 [-3.102, -1.464] (n=18, p_holm 0.000) | -1.672 [-3.099, -1.499] (n=18, p_holm 0.000) |

Median RMS by controller (all paths):

| controller | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| PID | 3.159 | 3.098 | 3.205 | 2.931 | 2.926 |
| PRED | 1.726 | 1.826 | 1.480 | 1.422 | 1.383 |
| RL | 2.678 | 2.086 | 2.390 | 1.626 | 1.576 |

## results/M11b  (M11b residual RL on PI+PRED vs PI+PRED (pre-registered, written before)

Zero-point windows (last 1 s of re-home / done, dot at 0): 96 windows in 48 trials; pan moved > 1.0 deg inside the window in **75 (78 %)**, > 0.5 deg in 77 (80 %); median window peak-to-peak 5.73 deg.

| hypothesis | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| H1: RL - PRED | -0.129 [-0.562, +0.167] (n=18, p_holm 0.305) | +0.158 [+0.012, +0.290] (n=18, p_holm 0.981) | +0.070 [-0.004, +0.081] (n=3, p_holm 0.875) | +0.088 [+0.044, +0.122] (n=18, p_holm 1.000) | +0.083 [+0.033, +0.160] (n=18, p_holm 1.000) |

Median RMS by controller (all paths):

| controller | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| PRED | 1.825 | 1.487 | 1.649 | 1.421 | 1.378 |
| RL | 1.745 | 1.598 | 1.727 | 1.555 | 1.512 |

## results/M12_frozen  (M12 frozen session: learned error model h1 (supervised on real rig PRE)

Zero-point windows (last 1 s of re-home / done, dot at 0): 119 windows in 60 trials; pan moved > 1.0 deg inside the window in **45 (38 %)**, > 0.5 deg in 45 (38 %); median window peak-to-peak 0.02 deg.

| hypothesis | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| H1: RL - PRED | -0.032 [-0.987, -0.002] (n=15, p_holm 0.015) | -0.002 [-0.303, +0.007] (n=15, p_holm 0.330) | -0.001 [-0.006, +0.003] (n=7, p_holm 0.688) | -0.001 [-0.089, +0.007] (n=15, p_holm 0.489) | +0.001 [-0.020, +0.023] (n=15, p_holm 1.000) |
| H2: RLA - PRED | +0.001 [-0.037, +0.277] (n=15, p_holm 0.789) | -0.000 [-0.003, +0.006] (n=15, p_holm 0.511) | -0.000 [-0.001, +0.003] (n=8, p_holm 0.688) | -0.000 [-0.001, +0.006] (n=15, p_holm 0.700) | -0.000 [-0.003, +0.006] (n=15, p_holm 1.000) |

Median RMS by controller (all paths):

| controller | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| PRED | 4.286 | 4.270 | 4.347 | 1.531 | 1.458 |
| RL | 2.099 | 1.752 | 4.268 | 1.528 | 1.516 |
| RLA | 4.325 | 4.273 | 4.347 | 1.621 | 1.601 |

## results/M12_frozen2  (M12 frozen session RERUN (new seed; the first attempt, results/M12_fro)

Zero-point windows (last 1 s of re-home / done, dot at 0): 120 windows in 60 trials; pan moved > 1.0 deg inside the window in **87 (72 %)**, > 0.5 deg in 91 (76 %); median window peak-to-peak 3.85 deg.

| hypothesis | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| H1: RL - PRED | +0.087 [-0.266, +0.654] (n=15, p_holm 1.000) | -0.005 [-0.116, +0.075] (n=15, p_holm 0.524) | -0.013 [-0.171, +0.145] (n=2, p_holm 1.000) | -0.016 [-0.082, +0.057] (n=15, p_holm 0.639) | +0.010 [-0.083, +0.093] (n=15, p_holm 1.000) |
| H2: RLA - PRED | +0.090 [-0.230, +0.495] (n=15, p_holm 1.000) | +0.025 [-0.116, +0.139] (n=15, p_holm 0.661) | +0.214 [-0.124, +0.501] (n=3, p_holm 1.000) | -0.014 [-0.120, +0.048] (n=15, p_holm 0.639) | +0.010 [-0.092, +0.043] (n=15, p_holm 1.000) |

Median RMS by controller (all paths):

| controller | raw | prereg | quiet | nomean | detr |
|---|---|---|---|---|---|
| PRED | 1.542 | 1.465 | 1.510 | 1.431 | 1.382 |
| RL | 1.633 | 1.424 | 1.500 | 1.346 | 1.333 |
| RLA | 1.678 | 1.462 | 1.439 | 1.361 | 1.354 |

