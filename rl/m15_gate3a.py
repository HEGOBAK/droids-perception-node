"""M15 gate 3a: is the static-gain effect real, with a fine tuning grid and a FIXED gain? (docs/M15/GATE1_PREREG.md, Gate 3a)
    python m15_gate3a.py train | test
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
import m15_gate1b as g
from baselines import TUNED
from m15_gate1 import GRID

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "M15", "gate3a")
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
FINE = dict(GRID, ff=[round(x, 2) for x in np.arange(0.3, 1.001, 0.05)], kp=[2, 3.5, 5, 8, 12, 20, 30], ki=[5, 10, 20, 40, 80, 120], bl=[0, 1, 2, 3])


def episode(a):
    name, kind, seed, cfg = a
    return g.episode(("G", kind, seed, cfg))


def train():
    pool = Pool(8); seeds = range(400000, 400040); out = {}
    for v, cal in (("G_nocal", 1.0), ("G_cal", 1.26)):
        obj = lambda cfg: float(np.mean(pool.map(episode, [(v, k, s, cfg) for k in ("random", "sine0.25") for s in seeds])))
        cur = {k: TUNED[k] for k in FINE}; cur["cal"] = cal; best = obj(cur)
        for sweep in range(2):
            for gk, vals in FINE.items():
                for x in vals:
                    if x == cur[gk]: continue
                    tr = dict(cur, **{gk: x}); sc = obj(tr)
                    if sc < best: best, cur = sc, tr
        out[v] = {"cfg": cur, "train_obj": best}; print(v, round(best, 4), cur, flush=True)
    json.dump(out, open(os.path.join(HERE, "m15_gate3a_params.json"), "w"), indent=1)


def test():
    prm = json.load(open(os.path.join(HERE, "m15_gate3a_params.json"))); pool = Pool(8); seeds = range(800000, 800200); os.makedirs(OUT, exist_ok=True); res = {}
    for kind in ("random", "sine0.25", "still"):
        r = {v: np.array(pool.map(episode, [(v, kind, s, prm[v]["cfg"]) for s in seeds])) for v in prm}; res[kind] = r
        d = r["G_cal"] - r["G_nocal"]; rng = np.random.default_rng(0); bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
        print(f"{kind:9s} G_nocal {r['G_nocal'].mean():.3f} G_cal {r['G_cal'].mean():.3f} diff {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{v}": a for k, r in res.items() for v, a in r.items()})


if __name__ == "__main__":
    {"train": train, "test": test}[sys.argv[1]]()
