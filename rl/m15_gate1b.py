"""M15 gate 1b: which actuator flaw matters, every variant retuned (docs/M15/GATE1_PREREG.md, Amendment 2).
    python m15_gate1b.py train | test
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
from sim import build_rig, limit, DT, SUB
from baselines import PIPred, TUNED, rms
from m15_gate1 import GRID

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "M15", "gate1b")
FAST = dict(tau=0.001, vmax=1e4)
PLANTS = {"A1": {}, "R_back": dict(backlash=0.0, deadband=0.0), "R_gain": dict(gain=1.0), "R_lag": FAST,
          "R_dead": dict(dead=0.0), "P": dict(gain=1.0, backlash=0.0, deadband=0.0, dead=0.0, **FAST)}
NOBL = {"R_back", "P"}


def make(name, kind, seed):
    rig = build_rig(kind, seed); rig.p.update(PLANTS[name])
    rig.cmd_fifo = [0.0] * int(round(rig.p.get("dead", 0.0) / (DT / SUB)))      # FIX of gate-1 bug
    return rig


def episode(args):
    name, kind, seed, cfg = args
    cfg = dict(cfg); cfg.setdefault("bl", 0); cal = cfg.pop("cal", 1.0)      # Amendment 3: command / cal at the servo-pulse stage (after the limit)
    rig = make(name, kind, seed); c = PIPred(**cfg); c.reset(); theta, errs = 0.0, []
    for _ in range(1000):
        theta = limit(c.track(rig.read()), theta); rig.step(theta / cal); errs.append(rig.err())
    return rms(np.abs(np.array(errs[50:])))


def train():
    pool = Pool(8); seeds = range(400000, 400040); out = {}
    for name in PLANTS:
        grid = dict(GRID) if name in NOBL else dict(GRID, bl=[0, 1, 2, 3])
        obj = lambda cfg: float(np.mean(pool.map(episode, [(name, k, s, cfg) for k in ("random", "sine0.25") for s in seeds])))
        cur = {k: TUNED[k] for k in grid}; cur["bl"] = 0 if name in NOBL else TUNED["bl"]; best = obj(cur)
        for sweep in range(2):
            for gk, vals in grid.items():
                for v in vals:
                    if v == cur[gk]: continue
                    tr = dict(cur, **{gk: v}); sc = obj(tr)
                    if sc < best: best, cur = sc, tr
        out[name] = {"cfg": cur, "train_obj": best}; print(name, round(best, 4), cur, flush=True)
    json.dump(out, open(os.path.join(HERE, "m15_gate1b_params.json"), "w"), indent=1)


def test():
    prm = json.load(open(os.path.join(HERE, "m15_gate1b_params.json"))); pool = Pool(8); seeds = range(600000, 600200); os.makedirs(OUT, exist_ok=True); res = {}
    for kind in ("random", "sine0.25", "still"):
        r = {n: np.array(pool.map(episode, [(n, kind, s, prm[n]["cfg"]) for s in seeds])) for n in PLANTS}; res[kind] = r
        rng = np.random.default_rng(0); print(f"{kind:9s} A1 {r['A1'].mean():.3f}")
        for n in PLANTS:
            if n == "A1": continue
            d = r[n] - r["A1"]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
            print(f"  {n:7s} {r[n].mean():.3f} diff vs A1 {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{n}": v for k, r in res.items() for n, v in r.items()})


if __name__ == "__main__":
    {"train": train, "test": test}[sys.argv[1]]()
