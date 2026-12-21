"""Compare A = PI (M5), B = PI+pred and C = RL in the simulator, on the SAME rigs and paths (paired).

    python3 evaluate.py runs/main                 # 40 episodes per path, about 1-2 min
    python3 evaluate.py runs/main --n 10 --ood    # also outside the training ranges
Prints RMS / p95 error per path and the paired difference C - B with a 95 % bootstrap interval.
Saves plots/eval.png.
"""
import argparse
import json
import os
from multiprocessing import Pool

import numpy as np
from sim import PATHS, TRAIN, OOD, ResidualEnv
from baselines import PI, PIPred, load_pred, run_episode, rms
from to_npz import NumpyPolicy

TEST_SEEDS = 300000                  # tuning uses 100000+, validation 200000+: never test on those


def rl_episode(run, kind, seed, ranges):
    """One episode with the exported policy (pure numpy, like the ESP32)."""
    cfg = json.load(open(os.path.join(run, "config.json")))
    cfg.pop("wide", None)
    policy, env = NumpyPolicy(os.path.join(run, "policy.npz")), ResidualEnv(**cfg)
    obs, _ = env.reset(options={"kind": kind, "seed": seed, "ranges": ranges})
    errors = []
    for _ in range(env.EP_LEN):
        obs, _, _, _, info = env.step([policy.residual(obs) / env.res_max])
        errors.append(info["err"])
    return np.abs(np.array(errors[50:]))           # skip the first second, like run_episode


def one(job):
    who, run, kind, seed, ood, pred = job
    ranges = OOD if ood else TRAIN
    if who == "A":
        e = run_episode(PI(), kind, seed, ranges)
    elif who == "B":
        e = run_episode(PIPred(**load_pred(pred)), kind, seed, ranges)
    else:
        e = rl_episode(run, kind, seed, ranges)
    return job, rms(e), float(np.percentile(e, 95))


def bootstrap(d, n=10000):
    means = np.random.default_rng(0).choice(d, (n, len(d))).mean(axis=1)
    return d.mean(), np.percentile(means, 2.5), np.percentile(means, 97.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--n", type=int, default=40, help="episodes per path")
    ap.add_argument("--ood", action="store_true", help="also test outside the training ranges")
    ap.add_argument("--pred", default="pred_params.json", help="predictor parameters for B")
    a = ap.parse_args()
    jobs = [(who, a.run, kind, TEST_SEEDS + i, ood, a.pred) for ood in ([False, True] if a.ood else [False])
            for who in "ABC" for kind in PATHS for i in range(a.n)]
    with Pool() as pool:
        results = pool.map(one, jobs)
    R = {}
    for (who, _, kind, _, ood, _), r, p95 in results:
        R.setdefault((ood, who, kind), []).append((r, p95))
    for ood in sorted({j[4] for j in jobs}):
        print("\n" + ("OUTSIDE the training ranges" if ood else "inside the training ranges") +
              f": mean RMS / p95 |error| (deg), {a.n} paired episodes per path")
        print("     " + "".join(f"{k:>14s}" for k in PATHS))
        for who, name in zip("ABC", ["A PI", "B PI+pred", "C RL"]):
            print(f"{name:10s}" + "".join(f"{np.mean([x[0] for x in R[ood, who, k]]):7.2f} /{np.mean([x[1] for x in R[ood, who, k]]):5.2f}"
                                          for k in PATHS))
        for ref in "AB":
            d = np.array([c[0] - r[0] for k in PATHS for c, r in zip(R[ood, "C", k], R[ood, ref, k])])
            m, lo, hi = bootstrap(d)
            print(f"C - {ref}: {m:+.2f} deg  [95 % CI {lo:+.2f}, {hi:+.2f}], pooled over all paths  (negative = RL better)")
    plot(R, a.n)


def plot(R, n):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs("plots", exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    for i, (who, name) in enumerate(zip("ABC", ["A PI (M5)", "B PI+pred", "C RL"])):
        ax.bar(np.arange(len(PATHS)) + 0.27 * i, [np.mean([x[0] for x in R[False, who, k]]) for k in PATHS], 0.27, label=name)
    ax.set_xticks(np.arange(len(PATHS)) + 0.27, PATHS)
    ax.set_ylabel("RMS ground-truth error (deg)"), ax.set_title(f"sim, {n} paired episodes per path")
    ax.legend(), ax.grid(axis="y", alpha=0.3)
    fig.tight_layout(), fig.savefig("plots/eval.png", dpi=120)


if __name__ == "__main__":
    main()
