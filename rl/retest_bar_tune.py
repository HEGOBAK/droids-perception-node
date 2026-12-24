"""R10 section 2: retune the predictor bar on the current sim. Fixed PI gains (S: kp 5, ki 40), cal 1.26, fine-grid coordinate descent from 3 starts.
Objective = mean RMS over the TRAIN mixture x --fit plant ranges, tuning seeds 100000..100000+N-1 (same for every candidate). Every evaluated candidate is logged with all metrics.
    python3 retest_bar_tune.py [N=120] -> ../results/R10/bar_tune.csv, bar_params.json"""
import sys, json, csv, os, itertools
import numpy as np
from multiprocessing import Pool
import retest_common as C
from sim import WIDE, build_rig, limit
from baselines import PIPred, rms
FIT = dict(WIDE, _mode="train", backlash=(0.3, 1.8), deadband=(0.2, 1.0), gain=(1.0, 1.4), rig_noise=(0.1, 0.4))
CAL = 1.26; KP, KI = 5, 40
GRID = dict(L0=np.round(np.arange(-0.03, 0.0301, 0.005), 4), alpha=np.round(np.arange(0.3, 1.001, 0.05), 3), beta=np.round(np.arange(0.3, 1.001, 0.05), 3),
            gamma=np.round(np.arange(0, 0.301, 0.05), 3), lead=np.round(np.arange(0, 0.2001, 0.025), 4), ff=np.round(np.arange(0.4, 0.901, 0.05), 3), bl=[0, 0.5, 1, 1.5, 2])
STARTS = {"A": dict(kp=3.5, ki=10, L0=0.0, alpha=0.7, beta=0.7, gamma=0.1, lead=0.025, ff=0.75, bl=2),
          "S": dict(L0=-0.01, alpha=0.5, beta=0.7, gamma=0.1, lead=0.1, ff=0.7, bl=1), "T_R": dict(L0=-0.01, alpha=0.5, beta=0.9, gamma=0.2, lead=0.1, ff=0.7, bl=1)}
def ep(a):
    cfg, seed = a; cfg = dict(cfg, kp=KP, ki=KI)
    rig = build_rig("train", seed, FIT); c = PIPred(**cfg); c.reset(); th, er, ths, pans = 0.0, [], [], []
    for _ in range(1000):
        th = limit(c.track(rig.read()), th); rig.step(th / CAL); er.append(rig.err()); ths.append(th); pans.append(rig.pan)
    pn, tt = np.array(pans[100:]), np.array(ths[100:])
    return rms(np.abs(np.array(er[100:]))), float(np.sqrt(np.mean(np.diff(pn, 2) ** 2))), float(np.mean(np.abs(np.diff(tt))))
POOL = None; LOG = []; CACHE = {}
def score(cfg, seeds, tag):
    key = (json.dumps(cfg, sort_keys=True), seeds[0], len(seeds))
    if key not in CACHE:
        r = np.array(POOL.map(ep, [(cfg, s) for s in seeds])); CACHE[key] = r.mean(0)
        LOG.append([tag, seeds[0], len(seeds), *[cfg[k] for k in ["L0", "alpha", "beta", "gamma", "lead", "ff", "bl"]], *CACHE[key]])
    return CACHE[key]
def descend(start, seeds, tag):
    cfg = {k: start[k] for k in GRID}; best = score(cfg, seeds, tag)[0]
    while True:
        changed = False
        for k in GRID:
            for v in GRID[k]:
                c2 = dict(cfg, **{k: float(v)}); s = score(c2, seeds, tag)[0]
                if s < best - 1e-9: cfg, best, changed = c2, s, True
        if not changed: return cfg, best
if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    POOL = Pool(8); tune = list(range(100000, 100000 + N)); val = list(range(200000, 200000 + N))
    res = {}
    for name, st in STARTS.items():
        cfg, b = descend(st, tune, f"tune_{name}"); res[name] = cfg; print(name, "->", round(b, 4), cfg, flush=True)
    for name, st in STARTS.items(): score({k: st[k] for k in GRID}, tune, f"start_{name}"); score({k: st[k] for k in GRID}, val, f"startval_{name}")
    tab = {n: (score(c, tune, f"tuneeval_{n}"), score(c, val, f"val_{n}")) for n, c in res.items()}
    for n, (t, v) in tab.items(): print(n, "tune rms %.4f val rms %.4f | jerk %.3f act %.3f" % (t[0], v[0], v[1], v[2]))
    S0 = score({k: STARTS["S"][k] for k in GRID}, val, "val_S_start")[0]; A0 = score({k: STARTS["A"][k] for k in GRID}, val, "val_A_start")[0]
    win = min(tab, key=lambda n: tab[n][0][0]); wv = tab[win][1][0]
    bar = dict(res[win]) if wv < S0 else {k: STARTS["S"][k] for k in GRID}
    out = dict(pipred=dict(kp=KP, ki=KI, **bar), cal=CAL, note=f"R10 bar: from start {win}; val RMS {wv:.4f} vs S(start) {S0:.4f} vs A {A0:.4f}; used {'tuned' if wv < S0 else 'S'}")
    json.dump(out, open("bar_params.json", "w"), indent=1); print(out["note"])
    os.makedirs("../results/R10", exist_ok=True)
    with open("../results/R10/bar_tune.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["tag", "seed0", "n", "L0", "alpha", "beta", "gamma", "lead", "ff", "bl", "rms", "jerk_S3", "act_S1"]); w.writerows(LOG)
