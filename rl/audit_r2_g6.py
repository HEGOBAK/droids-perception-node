"""M15 gate 6: decompose the oracle gap (docs/M15/GATE1_PREREG.md, Gate 6). python m15_gate6.py tune|test"""
import json, os, sys
from multiprocessing import Pool
import numpy as np
import os
os.environ['SIM_PRED_GATE'] = 'fw'
import sim; sim.GATE['pred'] = 'fw'; sim.TRAIN['rig_noise'] = (0.2, 0.2)   # AUDIT R2 best-fit sim
import m15_pred as m, m15_gate1b as g
from m15_gate3a import FINE

HERE = os.path.dirname(os.path.abspath(__file__)); PRM = os.path.join(HERE, "audit_r2_g6_params.json")
BASE = json.load(open(os.path.join(HERE, "m15_gate3a_params.json")))["G_cal"]["cfg"]
G = g.PLANTS["G"]
N0 = dict(noise_e=0.0, rig_noise=0.0, noise_v=0.0, drop=0.0); L0_ = dict(hidden=0.0, hidden_jitter=0.0, proc=0.0, disp=0.0); FP = dict(period=0.02)
VAR = {"V_base": {}, "V_noise0": N0, "V_lat0": L0_, "V_all": dict(N0, **L0_)}
for k, v in VAR.items(): g.PLANTS["G6:" + k] = dict(G, **v)
KINDS = ("random", "sine0.25", "C"); GR = {k: FINE[k] for k in ("alpha", "beta", "gamma", "L0", "kp", "ki", "lead", "ff", "bl")}


def episode(a):
    var, kind, seed, cfg = a; cfg = dict(cfg); cal = cfg.pop("cal", 1.0)
    orig = m.make_rig
    rig = (orig(kind, seed) if False else None)
    # build rig on the variant plant
    from sim import limit
    import baselines
    rigx = _rig(var, kind, seed); pr = m.ABG(**cfg); kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl") if k in cfg}
    c = m.PredCtl(pr, **kw); c.reset(); th, errs = 0.0, []
    for _ in range(1000):
        th = limit(c.track(rigx.read()), th); rigx.step(th / cal); errs.append(rigx.err())
    return m.rms(np.abs(np.array(errs[50:])))


def _rig(var, kind, seed):
    if kind in m.FAM:
        rig = g.make("G6:" + var, "still", seed); y = m.FAM[kind](np.random.default_rng(seed + 31337)); rig.path = (lambda yy: (lambda t: float(np.interp(t, m.TT, yy))))(y); return rig
    return g.make("G6:" + var, kind, seed)


def tune():
    pool = Pool(8); out = {}
    for var in VAR:
        obj = lambda cfg: float(np.mean(pool.map(episode, [(var, k, s, cfg) for k in KINDS for s in range(400000, 400012)])))
        cfg, best = dict(BASE), None; best = obj(cfg)
        for sw in range(2):
            for gk, vals in GR.items():
                for v in vals:
                    if cfg.get(gk) == v: continue
                    tr = dict(cfg, **{gk: v}); sc = obj(tr)
                    if sc < best: best, cfg = sc, tr
        out[var] = {"cfg": cfg, "train_obj": best}; print(var, round(best, 4), flush=True); json.dump(out, open(PRM, "w"), indent=1)


def test():
    prm = json.load(open(PRM)); pool = Pool(8); seeds = range(1200000, 1200200); rng = np.random.default_rng(0)
    for kind in KINDS:
        r = {v: np.array(pool.map(episode, [(v, kind, s, prm[v]["cfg"]) for s in seeds])) for v in VAR}
        print(f"{kind:9s} base {r['V_base'].mean():.3f}", flush=True)
        for v in VAR:
            if v == "V_base": continue
            d = r[v] - r["V_base"]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
            print(f"   {v:11s} {r[v].mean():.3f} diff {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]", flush=True)


if __name__ == "__main__":
    {"tune": tune, "test": test}[sys.argv[1]]()
