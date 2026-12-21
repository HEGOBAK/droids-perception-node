"""M15 gate 5: family-robust single controller (docs/M15/GATE1_PREREG.md, Gate 5). python m15_gate5.py tuneT|tuneS|test"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
import m15_pred as m
from baselines import TUNED
from m15_gate3a import FINE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "M15", "gate5"); os.makedirs(OUT, exist_ok=True)
PRM = os.path.join(HERE, "m15_gate5_params.json")
BASE = json.load(open(os.path.join(HERE, "m15_gate3a_params.json")))["G_cal"]["cfg"]
FAMS = ["random", "sine0.25", "D", "E", "B", "C"]; TRAIN = list(range(400000, 400012)); TEST = list(range(1100000, 1100200))
GR = {k: FINE[k] for k in ("alpha", "beta", "gamma", "L0", "kp", "ki", "lead", "ff", "bl")}


def mk(spec):
    return (lambda c: m.Bank(**c)) if spec == "bank" else (lambda c: m.ABG(**c))


def episode(a):
    kind, seed, spec, cfg = a; col = {"pe": [], "sm": None}
    r = m.run(kind, seed, dict(cfg), mk(spec), col); return r, col["sm"][0], col["sm"][2]


def cd(pool, obj, cfg, grids, tag, sweeps=2):
    best = obj(cfg); print(tag, "start", round(best, 4), flush=True)
    for sw in range(sweeps):
        for gk, vals in grids.items():
            for v in vals:
                if cfg.get(gk) == v: continue
                tr = dict(cfg, **{gk: v}); sc = obj(tr)
                if sc < best: best, cfg = sc, tr; print(tag, sw, gk, v, round(best, 4), flush=True)
    return cfg, best


def tuneT():
    pool = Pool(8); out = json.load(open(PRM)) if os.path.exists(PRM) else {}
    for F in FAMS:
        obj = lambda cfg: float(np.mean([r[0] for r in pool.map(episode, [(F, s, "abg", cfg) for s in TRAIN])]))
        cfg, sc = cd(pool, obj, dict(BASE), GR, "T_" + F); out["T_" + F] = {"cfg": cfg, "train_obj": sc}
        json.dump(out, open(PRM, "w"), indent=1)


def tuneS():
    pool = Pool(8); out = json.load(open(PRM)); ref = {F: out["T_" + F]["train_obj"] for F in FAMS}
    for spec in ("abg", "bank"):
        def obj(cfg): return float(np.mean([np.mean([r[0] for r in pool.map(episode, [(F, s, spec, cfg) for s in TRAIN])]) / ref[F] for F in FAMS]))
        g = dict(GR); start = dict(BASE)
        if spec == "bank": g = {k: v for k, v in GR.items() if k not in ("alpha", "beta", "gamma")}; g.update(lam=[0.25, 0.5, 1, 2, 4], r=[0.1, 0.2, 0.4]); start.update(lam=1.0, r=0.2)
        cfg, sc = cd(pool, obj, start, g, "S_" + spec.upper()); out["S_" + spec.upper()] = {"cfg": cfg, "train_obj": sc}; json.dump(out, open(PRM, "w"), indent=1)


def test():
    prm = json.load(open(PRM)); pool = Pool(8); res = {}
    for F in FAMS + ["still"]:
        T = prm["T_" + F]["cfg"] if F != "still" else BASE
        r = {"T": np.array(pool.map(episode, [(F, s, "abg", T) for s in TEST])), "S_ABG": np.array(pool.map(episode, [(F, s, "abg", prm["S_ABG"]["cfg"]) for s in TEST])),
             "S_BANK": np.array(pool.map(episode, [(F, s, "bank", prm["S_BANK"]["cfg"]) for s in TEST])), "A": np.array(pool.map(episode, [(F, s, "abg", BASE) for s in TEST]))}
        res[F] = r; rng = np.random.default_rng(0)
        print(f"{F:9s} " + " ".join(f"{n} {v[:,0].mean():.3f}(act {v[:,1].mean():.3f})" for n, v in r.items()), flush=True)
        for a, b in (("S_BANK", "S_ABG"), ("S_BANK", "T"), ("S_ABG", "T"), ("S_BANK", "A")):
            d = r[a][:, 0] - r[b][:, 0]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
            print(f"   {a} - {b}: {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{F}|{n}": v for F, r in res.items() for n, v in r.items()})


if __name__ == "__main__":
    {"tuneT": tuneT, "tuneS": tuneS, "test": test}[sys.argv[1]]()
