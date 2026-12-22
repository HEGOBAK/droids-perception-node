# R7 / rig gate 10 result (2026-12-22): the ML advantage does NOT replicate

Design: docs/AUDIT/R7_PREREG.md (Amendments 1-5, all committed before the data they govern). 120 trials = 5 blocks x 3 arms (frozen gate-9 arms A shipped, S retuned classic, L MLP) x 8 paths, protocol of Amendment 4, 0 LIMP, peak |pan| < 20 deg in every trial. Block 5 was rerun whole after a valid-frame dropout (Amendment 5); session 13's three good trials are excluded. Analysis output: results/AUDIT/rig_g10_analysis.txt.

| Registered test (paired by block x path) | n | result | verdict |
|---|---|---|---|
| H1_IF: L < S, in-family (sine30, rand3, rand4) | 15 | median -0.158, mean +0.063 [-0.129, +0.284], p = 0.58 | NOT supported |
| H1_OOF: L < S, out-of-family (sine07, tri20, hm1, hm2) | 20 | median +0.120, mean +0.157 [+0.002, +0.322], p = 0.97 | NOT supported (L is worse) |
| H0_IF: S < A | 15 | median -0.121, mean -0.155 [-0.206, -0.105], p_holm = 0.0001 | supported |
| H0_OOF: S < A | 20 | median -0.252, mean -0.273 [-0.443, -0.094], p_holm = 0.007 | supported |
| H2 smoothness, L vs S (IF): activity / jerk | 15 | -29.6 % [-31.4, -20.8] / -9.4 % [-9.4, +6.4] | activity ok; jerk upper +6.4 > +5 (borderline fail) |
| H2 (OOF): activity / jerk | 20 | -18.8 % [-24.7, -13.3] / +7.8 % [-5.2, +11.6] | activity ok; jerk fails |
| H3 still4: L - A | 15 | -0.395 [-0.645, -0.070] | passes |
| H3 still4: S - A | 15 | -0.015 [-0.413, +0.168] | FAILS (upper +0.168 > +0.10) |

Per path, median paired L - S (deg RMS): rand3 -0.18, rand4 -0.21 (replicates gate 9), sine30 +0.42, sine07 +0.58, hm1 +0.11, hm2 +0.10, tri20 -0.13 (n = 5 each, descriptive only).

Claims:
* ML claim ("a learned predictor beats the best classic on this rig"): NOT supported, in-family or out-of-family. The gate-9 win (L < S by 0.165 deg) was driven by the random-sum paths; on a fresh single sine (0.3 Hz, amp 9) and on the slow sine, L is clearly worse than S. The ranking does not generalize beyond random-sum paths.
* Classic claim (S < A with the 1.26 calibration): the accuracy part replicates twice (in and out of family), but the registered claim also requires H3 for S on the still dot, which FAILED by letter (upper CI +0.168 vs +0.10); so by the prereg rule the classic headroom is reported with that caveat, not as a clean claim.
* Smoothness: L's command activity is consistently lower than S's (-19 to -30 %); IMU jerk is about equal in-family and worse (+8 %) out of family. That smoothness gain is real in the command, not in the platform motion.

Sensitivity set (first block 1, Amendment 3 protocol with the pre-roll step; excluded from the primary test; 1 pair per path, rig_g10_sensitivity_b1): L - S sine30 +0.14, rand3 -0.09, rand4 -0.06, sine07 -0.05, tri20 -0.10, hm1 +0.27, hm2 -0.03. Same signs on sine30, rand3, rand4, hm1 and tri20 as the primary test; sine07 and hm2 differ in sign (single trials, within noise). It does not change the conclusion.

Sim vs rig: the sim predicted L < S on sine30/rand3/rand4 (-0.1 to -0.15); the rig confirmed that only for the random paths. It predicted L > S on sine07/hm1/hm2 (+0.05 to +0.07) and the rig shows larger gaps (+0.10 to +0.58). Shipped A rig/sim RMS ratios: 0.71-1.23.

Limitations: second placement (laptop position) untested; in-family amplitudes differ from gate 9 (sine30 9, rand4 12); dropout at one block was an unexplained setup drift (Amendment 5); n = 5 blocks per path; no image brightness telemetry.
Rig parked servo-off (build_m9_off).
