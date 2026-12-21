# R1 result (code rl/audit_r1.py, raw results/AUDIT/r1.json): F1 is real but is NOT the cause of the sim/rig gap

Median RMS over 100 plant draws (seeds 800000-800099), shipped PRED, plant G, rig paths, rig drift-corrected medians as reference:

| cell | rig | legacy gate (<0.2 s) | firmware gate (<0.5 s) |
|---|---|---|---|
| rand1 +0 | 1.76 | 1.65 (-6 %) | 1.84 (+4 %) |
| rand2 +0 | 1.25 | 1.46 (+17 %) | 1.65 (+32 %) |
| rand1 +60 | 2.04 | 1.73 (-15 %) | 2.80 (+37 %) |
| rand2 +60 | 1.55 | 1.48 (-5 %) | 2.61 (+69 %) |
| rand1 +120 | 2.75 | 4.26 (+55 %) | 3.74 (+36 %) |
| rand2 +120 | 2.27 | 4.35 (+92 %) | 3.55 (+56 %) |
| sine12 +0 | 1.52 | 1.57 (+3 %) | 1.64 (+8 %) |
| still6 +0 | 0.56 | 1.24 (+122 %) | 1.54 (+175 %) |
| cells within +-25 % | | 5 / 8 | 2 / 8 |

Pre-registered predictions: P1 (fw lowers +0 RMS 15-35 %, still6 < 0.8) **MISSED**: fw raises RMS (rand1 1.65 -> 1.84, still6 1.24 -> 1.54). P2 (smaller latency steps) **MISSED** for the +60 step, hit in direction at +120 (4.3 -> 3.7, still 36 % above rig). P3 (>= 6/8 within 25 %) **MISSED** (2/8; legacy 5/8).

Decision (rule from R1_PREREG): F1 is not confirmed as the main cause. The two gates differ in logic (the audit was right about the code), but removing the sim's freshness gate makes the sim fit the rig worse. Reason (hypothesis, not tested): with the gate the sim PRED holds its command over the oldest part of each frame cycle, which is protective; the firmware reaches the same frames with the real, lower-noise measurement stream. The AUDIT.md F1 text that says this "alone can explain" the 3x latency overstatement and the M11b pattern is **withdrawn**; what stays is "the sim and firmware PRED differ in this gate".

What the table does validate: the legacy sim matches the rig medians on moving paths at +0 ms (rand1 -6 %, rand2 +17 %, sine12 +3 %) and at +60 on rand2 (-5 %). It does NOT match: still (+122 %) and +120 ms latency (+55-92 %); the +60 rand1 step is also too small (legacy) or too large (fw). Consequence for R2-R4: only 0 ms moving-path metrics, on the legacy gate, are rig-validated; still, latency and any smoothness claim are not.

Gap not explained: still6 and the latency slope. F5 (noise library not split by path type) is the next candidate for still: R1b.
