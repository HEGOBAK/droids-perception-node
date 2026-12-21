# R1b / R1c result (rl/audit_r1b.py, rl/audit_r1c.py): the sim noise library is the still-dot gap; the freshness gate is the latency-cliff

R1b (pre-registered, R1b_PREREG.md; legacy gate, plant G, median RMS over 100 plant draws):

| rig_noise scale | still6 (rig 0.56) | rand1 (1.76) | rand2 (1.25) | sine12 (1.52) |
|---|---|---|---|---|
| 0 | 0.42 | 1.50 | 1.24 | 1.40 |
| **0.2** | **0.67 (+20 %)** | **1.49 (-15 %)** | **1.28 (+2 %)** | **1.42 (-7 %)** |
| 1.0 (top of the default 0.4-1.0 range) | 1.50 | 1.81 | 1.66 | 1.72 |

Prediction hit (0 -> 0.3-0.7, 0.2 -> 0.4-0.9). Decision rule met at scale 0.2: all four cells within +-25 %. **F5 is confirmed**: the default sim noise (library x 0.4-1.0) is about 2-5x too large; it alone explains sim still 1.2-1.5 vs rig 0.56. Every M14 gate 2a and M15 gate (and M11b policies trained after cc08438: f1-f3, g0-g3) ran at that scale, so their `still` rows and part of their moving-path rows were computed in a sim that was too noisy. M10/M11/M11b d1 used the older noise_e model.

R1c (diagnostic, not pre-registered, same setup, rig_noise 0.2): added latency, rand1 / rand2 median RMS at +0, +60, +120 ms.
* rig: 1.76 / 2.04 / 2.75 and 1.25 / 1.55 / 2.27.
* legacy gate: 1.49 / 1.49 / 4.26 and 1.28 / 1.18 / 4.35. No rise at +60 and a cliff at +120: at +120 every frame is older than 0.2 s on arrival, so the sim PRED never acts. **This cliff is the F1 mismatch and it is what made the sim's +120 ms number 4.7.**
* firmware gate: 1.70 / 2.30 / 3.74 and 1.48 / 2.06 / 3.34. Smooth and monotone like the rig; +0 within +19 %; slope about 2x the rig's (+2.0 vs +1.0 deg over 120 ms), previously 3x.

Best-fit sim so far for R2-R4: **firmware gate + rig_noise 0.2**. Validated: moving paths and still at +0 ms (R1b numbers were with the legacy gate; the fw-gate +0 cells are rand1 +0.04 / rand2 +0.18 within 25 %). Not validated: latency magnitude (about 2x too steep), smoothness (gate 7 failed it), still under the fw gate (not rerun at 0.2). Ceilings that depend on latency (4a, 6) therefore remain upper bounds.
