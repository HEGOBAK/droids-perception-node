"""AUDIT R4 (docs/AUDIT/R4_PREREG.md). python audit_r4.py gen|fit|tune|test   (best-fit sim: fw gate + rig_noise 0.2)"""
import json, os, sys, math
os.environ["SIM_PRED_GATE"] = "fw"
import numpy as np
from multiprocessing import Pool
import sim; sim.GATE["pred"] = "fw"; sim.TRAIN["rig_noise"] = (0.2, 0.2)
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_pred as m
from m15_gate3a import FINE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "AUDIT", "r4"); os.makedirs(OUT, exist_ok=True)
BASE = json.load(open(os.path.join(HERE, "m15_gate3a_params.json")))["G_cal"]["cfg"]
TT = m.TT
def fam_R(rng): return RandomPath(15.0, 40.0, int(rng.integers(1 << 30)), 0.5).bearing(TT)
def fam_S(rng): f, a, ph = rng.uniform(0.1, 0.4), rng.uniform(8, 20), rng.uniform(0, 2 * math.pi); return a * np.sin(2 * math.pi * f * TT + ph)
def fam_Z(rng): return np.full(len(TT), rng.uniform(-12, 12))
m.FAM.update(R=fam_R, S=fam_S, Z=fam_Z)
MIX = ("R", "S", "Z"); TRAIN_SEEDS = list(range(400000, 400016)); TEST_KINDS = ("R", "sine0.25", "still", "D", "E"); TEST_SEEDS = list(range(1300000, 1300200))
CTL = {k: FINE[k] for k in ("kp", "ki", "lead", "ff")}; CTL["bl"] = [0, 1, 2, 3]; ABGG = {k: FINE[k] for k in ("alpha", "beta", "gamma", "L0")}

def mk_of(spec):
    if spec["type"] == "abg": return lambda c: m.ABG(**c)
    return lambda c: m.Learned(spec["npz"])

def episode(a):
    kind, seed, spec, cfg = a; col = {"sm": None}
    r = m.run(kind, seed, dict(cfg), mk_of(spec), col)
    return (r,) + tuple(col["sm"])           # rms, act, rev/s, pan-jerk, pan-rev/s

def gen_one(a):
    kind, seed = a; col = {"X": [], "y": [], "rng": np.random.default_rng(seed + 5)}
    m.run(kind, seed, dict(BASE), lambda c: m.ABG(**c), col); return np.array(col["X"]), np.array(col["y"])

def gen():
    pool = Pool(8); res = pool.map(gen_one, [(k, s) for k in MIX for s in range(410000, 410300)])
    X = np.concatenate([r[0] for r in res if len(r[0])]); y = np.concatenate([r[1] for r in res if len(r[1])]); np.savez(os.path.join(OUT, "train_data.npz"), X=X, y=y); print("dataset", X.shape, "y sd", y.std())

def fit():
    import torch
    z = np.load(os.path.join(OUT, "train_data.npz")); X, y = z["X"], z["y"]; mu, sd = X.mean(0), X.std(0) + 1e-6; Xs = (X - mu) / sd; ysd = y.std(); yn = y / ysd
    rng = np.random.default_rng(0); idx = rng.permutation(len(X)); va = idx[: len(X) // 10]; tr = idx[len(X) // 10:]
    A = np.c_[Xs[tr], np.ones(len(tr))]; w = np.linalg.solve(A.T @ A + 1.0 * np.eye(A.shape[1]), A.T @ yn[tr])
    pr = np.c_[Xs[va], np.ones(len(va))] @ w; print("ridge val RMSE deg", float(np.sqrt(np.mean((pr - yn[va]) ** 2)) * ysd), "no-pred", float(np.sqrt(np.mean(yn[va] ** 2)) * ysd))
    np.savez(os.path.join(OUT, "ridge.npz"), imu=False, n=1, W0=w[:-1].reshape(-1, 1), b0=np.array([w[-1]]), mu=mu, sd=sd, ysd=ysd)
    torch.manual_seed(0); net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], 64), torch.nn.ReLU(), torch.nn.Linear(64, 64), torch.nn.ReLU(), torch.nn.Linear(64, 1))
    opt = torch.optim.Adam(net.parameters(), 1e-3, weight_decay=1e-4); Xt = torch.tensor(Xs, dtype=torch.float32); yt = torch.tensor(yn, dtype=torch.float32); best = (1e9, None); trt = torch.tensor(tr); vat = torch.tensor(va)
    for ep in range(60):
        p = trt[torch.randperm(len(trt))]
        for i in range(0, len(p), 512):
            b = p[i:i + 512]; loss = ((net(Xt[b]).squeeze(-1) - yt[b]) ** 2).mean(); opt.zero_grad(); loss.backward(); opt.step()
        with torch.no_grad(): v = ((net(Xt[vat]).squeeze(-1) - yt[vat]) ** 2).mean().item()
        if v < best[0]: best = (v, {k: x.clone() for k, x in net.state_dict().items()})
    net.load_state_dict(best[1]); L = [l for l in net if hasattr(l, "weight")]; kw = dict(imu=False, n=len(L), mu=mu, sd=sd, ysd=ysd)
    for i, l in enumerate(L): kw[f"W{i}"] = l.weight.detach().numpy().T.astype(np.float64); kw[f"b{i}"] = l.bias.detach().numpy().astype(np.float64)
    np.savez(os.path.join(OUT, "mlp.npz"), **kw); print("mlp val RMSE deg", float(np.sqrt(best[0]) * ysd))

def objective(pool, spec, cfg, fams):
    return float(np.mean([r[0] for r in pool.map(episode, [(k, s, spec, cfg) for k in fams for s in TRAIN_SEEDS])]))

def cd(pool, spec, cfg, grids, fams, tag):
    best = objective(pool, spec, cfg, fams)
    for sweep in range(2):
        for gk, vals in grids.items():
            for v in vals:
                if cfg.get(gk) == v: continue
                tr = dict(cfg, **{gk: v}); sc = objective(pool, spec, tr, fams)
                if sc < best: best, cfg = sc, tr
    print(tag, round(best, 4), flush=True); return cfg, best

def tune():
    pool = Pool(8); out = {}; ab = {"type": "abg"}
    out["S"] = cd(pool, ab, dict(BASE), dict(ABGG, **CTL), MIX, "S (mixture classic)")[0]
    for k in TEST_KINDS: out["T_" + k] = cd(pool, ab, dict(BASE), dict(ABGG, **CTL), (k,), "T_" + k)[0]
    for nm in ("ridge", "mlp"): out["L_" + nm] = cd(pool, {"type": "learned", "npz": os.path.join(OUT, nm + ".npz")}, dict(BASE), dict(CTL, L0=FINE["L0"]), MIX, "L_" + nm)[0]
    json.dump(out, open(os.path.join(OUT, "params.json"), "w"), indent=1)

def boot(d, rng): b = [rng.choice(d, len(d)).mean() for _ in range(5000)]; return d.mean(), np.percentile(b, 2.5), np.percentile(b, 97.5)

def test():
    P = json.load(open(os.path.join(OUT, "params.json"))); pool = Pool(8); rng = np.random.default_rng(0); ab = {"type": "abg"}
    NAMES = ("rms", "act", "rev/s", "jerk", "panrev/s")
    for kind in TEST_KINDS:
        arms = {"T": (ab, P["T_" + kind]), "S": (ab, P["S"]), "L_ridge": ({"type": "learned", "npz": os.path.join(OUT, "ridge.npz")}, P["L_ridge"]), "L_mlp": ({"type": "learned", "npz": os.path.join(OUT, "mlp.npz")}, P["L_mlp"])}
        r = {n: np.array(pool.map(episode, [(kind, s, sp, c) for s in TEST_SEEDS])) for n, (sp, c) in arms.items()}
        print(f"\n{kind}: " + " | ".join(f"{n} rms {r[n][:,0].mean():.3f} act {r[n][:,1].mean():.3f} jerk {r[n][:,3].mean():.3f}" for n in r), flush=True)
        for n in ("S", "L_ridge", "L_mlp"):
            print(f"   {n:8s} - T: " + "  ".join(f"{NAMES[j]} {boot(r[n][:, j] - r['T'][:, j], rng)[0]:+.3f} [{boot(r[n][:, j] - r['T'][:, j], rng)[1]:+.3f},{boot(r[n][:, j] - r['T'][:, j], rng)[2]:+.3f}]" for j in (0, 1, 3)), flush=True)
if __name__ == "__main__":
    {"gen": gen, "fit": fit, "tune": tune, "test": test}[sys.argv[1]]()
