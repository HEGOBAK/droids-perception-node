"""M15 gate 1: actuator-oracle kill-gate (docs/M15/GATE1_PREREG.md).

    python m15_gate1.py train   tune O1 on train seeds -> m15_gate1_o1.json
    python m15_gate1.py test    one-shot test on test seeds -> results/M15/gate1/
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
from sim import build_rig, limit
from baselines import PIPred, TUNED, rms

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "results", "M15", "gate1")
PERFECT = dict(gain=1.0, backlash=0.0, deadband=0.0, dead=0.0, tau=0.001, vmax=1e4)
VARIANTS = {   # name -> (plant override, controller override, o1?)
    "A": ({}, {}, False),
    "O0": (PERFECT, {"bl": 0}, False),
    "O1": (PERFECT, {"bl": 0}, True),
    "A1": ({}, {}, "A1"),   # AMENDMENT 1: shipped plant, same grid/objective/seeds as O1 (bl searched too)
    "X_back": (dict(backlash=0.0, deadband=0.0), {"bl": 0}, False),
    "X_dead": (dict(dead=0.0), {}, False),
    "X_gain": (dict(gain=1.0), {}, False),
    "X_lag": (dict(tau=0.001, vmax=1e4), {}, False),
    "A4": (dict(backlash=4.0, deadband=2.0), {}, False),
    "O0_4": (dict(PERFECT, backlash=0.0), {"bl": 0}, False),   # same as O0 (kept for symmetry with A4: baseline with bad plant vs perfect)
}


def episode(args):
    name, kind, seed, o1 = args
    plant, ctl, use_o1 = VARIANTS[name]
    cfg = dict(TUNED); cfg.update(ctl)
    if use_o1 is True:
        cfg.update(o1["o1"])
    elif use_o1 == "A1":
        cfg.update(o1["a1"])
    rig = build_rig(kind, seed); rig.p.update(plant)
    c = PIPred(**cfg); c.reset(); theta, errs = 0.0, []
    for _ in range(1000):
        theta = limit(c.track(rig.read()), theta); rig.step(theta); errs.append(rig.err())
    return rms(np.abs(np.array(errs[50:])))


GRID = dict(kp=[2, 3.5, 5, 8, 12, 20], ki=[5, 10, 20, 40, 80], L0=[-0.03, -0.01, 0.0, 0.02, 0.05],
            alpha=[0.5, 0.7, 0.85, 1.0], beta=[0.3, 0.5, 0.7, 0.9, 1.2], gamma=[0.0, 0.05, 0.1, 0.2],
            lead=[0, 0.025, 0.05, 0.1], ff=[0.25, 0.5, 0.75, 1.0])


def objective(pool, o1, seeds, name="O1"):
    key = "o1" if name == "O1" else "a1"
    jobs = [(name, k, s, {key: o1}) for k in ("random", "sine0.25") for s in seeds]
    return float(np.mean(pool.map(episode, jobs)))


def train(name="O1"):
    seeds = list(range(400000, 400040)); pool = Pool(8)
    grid = dict(GRID, bl=[0, 1, 2, 3]) if name == "A1" else GRID
    cur = {k: TUNED[k] for k in grid}; best = objective(pool, cur, seeds, name); print(name, "start", best, flush=True)
    for sweep in range(2):
        for gk, vals in grid.items():
            for v in vals:
                if v == cur[gk]: continue
                tr = dict(cur, **{gk: v}); sc = objective(pool, tr, seeds, name)
                if sc < best: best, cur = sc, tr; print(f"sweep{sweep} {gk}={v} -> {best:.4f}", flush=True)
    fn = os.path.join(HERE, "m15_gate1_params.json"); d = json.load(open(fn)) if os.path.exists(fn) else {}
    d[name.lower()] = cur; d[name.lower() + "_train_obj"] = best; d["seeds"] = "400000-400039"; json.dump(d, open(fn, "w"), indent=1)
    print("saved", cur, best)


def test():
    o1 = json.load(open(os.path.join(HERE, "m15_gate1_params.json")))
    seeds = list(range(500000, 500200)); pool = Pool(8); os.makedirs(OUT, exist_ok=True); res = {}
    for kind in ("random", "sine0.25", "still", "sine0.5"):
        r = {n: np.array(pool.map(episode, [(n, kind, s, o1) for s in seeds])) for n in VARIANTS if n != "O0_4"}
        res[kind] = r; rng = np.random.default_rng(0)
        print(f"{kind:9s} A {r['A'].mean():.3f}", flush=True)
        for n in r:
            if n == "A": continue
            d = r[n] - r["A"]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
            print(f"  {n:7s} {r[n].mean():.3f} diff vs A {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
        for n in ("O0", "O1"):
            d = r[n] - r["A1"]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
            print(f"  {n:7s} diff vs A1 {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}   (A1 {r['A1'].mean():.3f})", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{n}": v for k, r in res.items() for n, v in r.items()})


if __name__ == "__main__":
    if sys.argv[1] == "train": train(sys.argv[2])
    else: test()
