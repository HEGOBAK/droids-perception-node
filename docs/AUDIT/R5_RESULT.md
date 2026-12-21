# R5 result (rl/train.py --fit --reward sq, rl/audit_r5_eval.py; logs results/AUDIT/r5_train_s*.log, r5_eval_s2.log, r5_eval_r5_s2.json): the retrained residual does NOT beat PRED, even in the best-fit sim

Training as pre-registered (R5_PREREG.md): 3 seeds x 1.2 M steps (about 3 min each), validation RMS best 3.961 / 4.037 / 3.949; the lowest (seed 2) was evaluated once, no tuning afterwards.
One-shot test, 200 paired seeds 300000-300199, plant G + noise 0.2 + firmware gate, rig paths. PRED = identical base with residual 0.

| cell | PRED | RL | RL - PRED [95 % CI] | travel RL/PRED |
|---|---|---|---|---|
| rand1 | 2.03 | 2.04 | +0.008 [-0.054, +0.069] | 1.37 |
| rand2 | 1.83 | 2.11 | +0.281 [+0.211, +0.357] | 1.49 |
| sine12 | 1.79 | 2.18 | +0.384 [+0.306, +0.467] | 1.35 |
| still6 (sim unvalidated) | 1.34 | 1.66 | +0.317 [+0.180, +0.464] | 1.32 |
| held-out rigs (FIT tails, random family) | 4.70 | 4.58 | -0.124 [-0.261, +0.017] | 1.11 |
| pooled 3 moving paths | | | **+0.224 [+0.180, +0.268] worse** | |

Prediction (gain 0.00-0.12, still worse): **moving paths missed on the bad side** (RL is worse by 0.22, I predicted a small gain), still hit (worse). Decision under the pre-registered bar: (a) pooled gain >= 0.15 FAILED, (b) below 0 on each path FAILED, (c) travel <= 1.5 met, (d) held-out gain with CI < 0 FAILED (CI crosses 0). **No rig smoke is recommended. The M11b negative stands on the corrected sim; the earlier sim promise (30-40 % gain) is gone, i.e. it was produced by the sim errors in AUDIT F4/F5, not by a policy that was good but mistransferred.**
What this does not show: the training budget was fixed small (1.2 M steps, one configuration, 3 seeds) and the policy is more than 8 % worse on sine12 even in sim, which suggests the objective (squared error with penalties 0.15 / 1.0 tuned for the old L1 reward) now over-penalises correction; a different penalty setting, bigger budget or different design is a new pre-registered experiment, not a rerun. The still6 row uses a sim that is not rig-validated under the firmware gate.
