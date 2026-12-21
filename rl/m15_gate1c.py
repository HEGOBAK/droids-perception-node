"""M15 gate 1c: oracle on plants fitted to the rig REV test (docs/M15/GATE1_PREREG.md, Gate 1c).
    python m15_gate1c.py train | test
"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
import m15_gate1b as g
from baselines import TUNED
from m15_gate1 import GRID

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "M15", "gate1c")
BASE = {"C1": dict(backlash=0.85, deadband=0.425), "C2": dict(backlash=0.32, deadband=0.16)}
VARS = {"A1c": {}, "A1cal": {}, "R_back": dict(backlash=0.0, deadband=0.0), "R_gain": dict(gain=1.0), "R_dead": dict(dead=0.0),
        "P": dict(gain=1.0, backlash=0.0, deadband=0.0, dead=0.0, **g.FAST), "P_d": dict(gain=1.0, backlash=0.0, deadband=0.0, **g.FAST)}
NOBL = {"R_back", "P", "P_d"}
for pl, b in BASE.items():
    for v, o in VARS.items(): g.PLANTS[f"{pl}:{v}"] = dict(b, **o)


CAL = 1.26


def train(only=None):
    pool = Pool(8); seeds = range(400000, 400040); fn = os.path.join(HERE, "m15_gate1c_params.json")
    out = json.load(open(fn)) if (only and os.path.exists(fn)) else {}
    for pl in BASE:
        for v in VARS:
            if only and v != only: continue
            name = f"{pl}:{v}"; grid = dict(GRID) if v in NOBL else dict(GRID, bl=[0, 1, 2, 3])
            obj = lambda cfg: float(np.mean(pool.map(g.episode, [(name, k, s, cfg) for k in ("random", "sine0.25") for s in seeds])))
            cur = {k: TUNED[k] for k in grid}; cur["bl"] = 0 if v in NOBL else TUNED["bl"]
            if v == "A1cal": cur["cal"] = CAL
            best = obj(cur)
            for sweep in range(2):
                for gk, vals in grid.items():
                    for x in vals:
                        if x == cur[gk]: continue
                        tr = dict(cur, **{gk: x}); sc = obj(tr)
                        if sc < best: best, cur = sc, tr
            out[name] = {"cfg": cur, "train_obj": best}; print(name, round(best, 4), flush=True)
    json.dump(out, open(fn, "w"), indent=1)


def test():
    prm = json.load(open(os.path.join(HERE, "m15_gate1c_params.json"))); pool = Pool(8); seeds = range(700000, 700200); os.makedirs(OUT, exist_ok=True); res = {}
    for pl in BASE:
        for kind in ("random", "sine0.25", "still"):
            r = {v: np.array(pool.map(g.episode, [(f"{pl}:{v}" if v != "A1cal" else f"{pl}:A1c", kind, s, prm[f"{pl}:{v}"]["cfg"]) for s in seeds])) for v in VARS}
            res[f"{pl}|{kind}"] = r; rng = np.random.default_rng(0); base = "A1c" if r["A1c"].mean() <= r["A1cal"].mean() else "A1cal"
            print(f"{pl} {kind:9s} A1c {r['A1c'].mean():.3f} A1cal {r['A1cal'].mean():.3f} best classic = {base}")
            for v in VARS:
                if v in ("A1c", "A1cal"): continue
                d = r[v] - r[base]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
                print(f"  {v:7s} {r[v].mean():.3f} diff {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{v}": a for k, r in res.items() for v, a in r.items()})


if __name__ == "__main__":
    train(sys.argv[2] if len(sys.argv) > 2 else None) if sys.argv[1] == "train" else test()
