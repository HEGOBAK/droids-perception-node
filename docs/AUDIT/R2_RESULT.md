# R2 result (rl/audit_r2_g6.py, rl/audit_r2_oracle.py; logs results/AUDIT/r2_*.log): ceilings on the best-fit sim

Sim = plant G + firmware gate + rig_noise 0.2 (R1/R1b). Every variant retuned on train seeds; paired test seeds, 200 each, 95 % bootstrap CI. Latency-derived rows are UPPER BOUNDS (sim latency slope is ~2x the rig's, R1c).

| family | retuned base RMS | noise removed | latency removed | both removed |
|---|---|---|---|---|
| random | 0.939 | -0.056 [-0.068, -0.043] | **-0.345 [-0.390, -0.303]** | -0.372 |
| sine0.25 | 1.128 | -0.076 [-0.085, -0.068] | **-0.443 [-0.477, -0.411]** | -0.462 |
| C stop-go | 2.230 | -0.009 [-0.039, +0.023] | **-1.205 [-1.291, -1.123]** | -1.244 |

Oracle target state (true w, v, a now; gate 4a code, baseline = the retuned V_base config, T0 retuned): random **-0.329 [-0.389, -0.275]**, sine0.25 **-0.538 [-0.574, -0.504]**, still -0.131 [-0.170, -0.093].

Predictions: V_base random 1.3-1.8: MISS (0.94; the fixed sim and a retune make the classic much better than the 1.26-1.3 of M15, so the headroom is smaller in absolute terms); oracle 0.3-0.65 on random: hit (0.33, lower edge); lat0 0.15-0.5: hit (0.35); noise0 0.0-0.15: hit (0.06, M15 had 0.23 with the too-noisy sim); latency larger than noise: hit.
Decision: "target information is the barrier" survives: oracle gain >= 0.15 on random and sine0.25 with CI < 0 and lat0 > noise0. Magnitudes shrank (0.68 -> 0.33 on random, 0.54 -> 0.35 for latency; the old noise share 0.23 -> 0.06): the M15 ceiling ladder was roughly 2x too high on the old sim, as the rig latency test suggested. The retuned classic baseline 0.94 vs the shipped PRED 1.7-1.8 in the sim is a separate headroom claim (untested on the rig): see R4 for what a rig run would compare.
