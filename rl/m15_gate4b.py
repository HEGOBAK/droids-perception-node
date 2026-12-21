"""M15 gate 4b driver. python m15_gate4b.py gen|fit|tuneC|tuneL|test"""
import json, os, sys, time
from multiprocessing import Pool
import numpy as np
import m15_pred as m
from baselines import TUNED
from m15_gate3a import FINE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "M15", "gate4b"); os.makedirs(OUT, exist_ok=True)
BASE = json.load(open(os.path.join(HERE, "m15_gate3a_params.json")))["G_cal"]["cfg"]
TRAIN_SEEDS = list(range(400000, 400024)); TRAIN_FAM = ("B", "C")
TEST_KINDS = ("random", "sine0.25", "D", "E", "still"); TEST_SEEDS = list(range(1000000, 1000200))


def mk_of(spec):
    t = spec["type"]
    if t == "abg": return lambda c: m.ABG(**c)
    if t == "poly": return lambda c: m.Poly(**c)
    if t == "learned": return lambda c: m.Learned(spec["npz"])


def episode(a):
    kind, seed, spec, cfg = a; col = {"pe": [], "sm": None}
    r = m.run(kind, seed, dict(cfg), mk_of(spec), col)
    return r, (float(np.sqrt(np.mean(np.square(col["pe"])))) if col["pe"] else float("nan")), col["sm"][0], col["sm"][1], col["sm"][2], col["sm"][3]


IMU = os.environ.get("M15_IMU") == "1"
SUF = "_imu" if IMU else ""


def gen_one(a):
    kind, seed = a; col = {"X": [], "y": [], "rng": np.random.default_rng(seed + 5), "imu": IMU}
    m.run(kind, seed, dict(BASE), lambda c: m.ABG(**c), col); return np.array(col["X"]), np.array(col["y"])


def gen():
    pool = Pool(8); jobs = [(k, s) for k in TRAIN_FAM for s in range(410000, 410200)]
    res = pool.map(gen_one, jobs); X = np.concatenate([r[0] for r in res]); y = np.concatenate([r[1] for r in res])
    np.savez(os.path.join(OUT, f"train_data{SUF}.npz"), X=X, y=y); print("dataset", X.shape, "y sd", y.std())


def fit():
    from sklearn.linear_model import Ridge
    from sklearn.neural_network import MLPRegressor
    z = np.load(os.path.join(OUT, f"train_data{SUF}.npz")); X, y = z["X"], z["y"]; mu, sd = X.mean(0), X.std(0) + 1e-6; Xs = (X - mu) / sd; ysd = y.std(); yn = y / ysd
    n = len(X); rng = np.random.default_rng(0); idx = rng.permutation(n); va = idx[: n // 10]; tr = idx[n // 10:]
    rid = Ridge(alpha=1.0).fit(Xs[tr], yn[tr]); mlp = MLPRegressor(hidden_layer_sizes=(64, 64), max_iter=300, early_stopping=True, random_state=0).fit(Xs[tr], yn[tr])
    for name, mod in (("ridge", rid), ("mlp", mlp)):
        print(name, "val RMSE (deg):", float(np.sqrt(np.mean((mod.predict(Xs[va]) - yn[va]) ** 2)) * ysd), " (predict w_last: ", float(np.sqrt(np.mean(yn[va] ** 2)) * ysd), ")")
    np.savez(os.path.join(OUT, f"ridge{SUF}.npz"), imu=IMU, n=1, W0=rid.coef_.reshape(-1, 1), b0=np.array([rid.intercept_]), mu=mu, sd=sd, ysd=ysd)
    kw = dict(imu=IMU, n=len(mlp.coefs_), mu=mu, sd=sd, ysd=ysd)
    for i, (W, b) in enumerate(zip(mlp.coefs_, mlp.intercepts_)): kw[f"W{i}"] = W; kw[f"b{i}"] = b
    np.savez(os.path.join(OUT, f"mlp{SUF}.npz"), **kw)


def objective(pool, spec, cfg):
    jobs = [(k, s, spec, cfg) for k in TRAIN_FAM for s in TRAIN_SEEDS]
    return float(np.mean([r[0] for r in pool.map(episode, jobs)]))


def cd(pool, spec, cfg, grids, tag):
    best = objective(pool, spec, cfg); print(tag, "start", round(best, 4), flush=True)
    for sweep in range(2):
        for gk, vals in grids.items():
            for v in vals:
                if cfg.get(gk) == v: continue
                tr = dict(cfg, **{gk: v}); sc = objective(pool, spec, tr)
                if sc < best: best, cfg = sc, tr; print(tag, sweep, gk, v, round(best, 4), flush=True)
    return cfg, best


def tune(which):
    pool = Pool(8); fn = os.path.join(HERE, "m15_gate4b_params.json"); out = json.load(open(fn)) if os.path.exists(fn) else {}
    ctl = {k: FINE[k] for k in ("kp", "ki", "lead", "ff")}; ctl["bl"] = [0, 1, 2, 3]
    if which == "C":
        cands = {}
        spec = {"type": "poly"}; best_p = None
        for N in (6, 8, 12, 16):
            for o in (1, 2, 3):
                for f in (0.8, 0.9, 1.0):
                    cfg = dict(BASE, N=N, order=o, forget=f); sc = objective(pool, spec, cfg)
                    if best_p is None or sc < best_p[0]: best_p = (sc, cfg)
        print("poly best grid", best_p[0], best_p[1], flush=True)
        cfgp, scp = cd(pool, spec, best_p[1], ctl, "poly-ctl")
        specA = {"type": "abg"}; g2 = {k: FINE[k] for k in ("alpha", "beta", "gamma", "L0")}; g2.update(ctl)
        cfga, sca = cd(pool, specA, dict(BASE), g2, "abg-retune")
        out["C_poly"] = {"cfg": cfgp, "train_obj": scp}; out["C_abg"] = {"cfg": cfga, "train_obj": sca}
        out["C"] = out["C_poly"] if scp <= sca else out["C_abg"]; out["C"]["which"] = "poly" if scp <= sca else "abg"; print("C =", out["C"]["which"], flush=True)
    else:
        for nm in ("ridge", "mlp"):
            spec = {"type": "learned", "npz": os.path.join(OUT, nm + SUF + ".npz")}; cfg, sc = cd(pool, spec, dict(BASE), dict(ctl, L0=FINE["L0"]), "L-" + nm + SUF)
            out["L_" + nm + SUF] = {"cfg": cfg, "train_obj": sc}
    json.dump(out, open(fn, "w"), indent=1)


def pareto():
    """Classic front: ABG beta/gamma/alpha swept (filter gain), everything else = C params. Points = (mean RMS, mean |d cmd|) pooled over random+sine0.25 on TRAIN-distinct sweep seeds 420000-420039."""
    prm = json.load(open(os.path.join(HERE, "m15_gate4b_params.json"))); pool = Pool(8); base = prm["C_abg"]["cfg"]; pts = []
    for sc in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
        for lead in (0.0, base["lead"]):
            cfg = dict(base, beta=base["beta"] * sc, gamma=base["gamma"] * sc, lead=lead)
            r = np.array(pool.map(episode, [(k, s, {"type": "abg"}, cfg) for k in ("random", "sine0.25") for s in range(420000, 420040)]))
            pts.append({"scale": sc, "lead": lead, "rms": float(r[:, 0].mean()), "act": float(r[:, 2].mean()), "rev": float(r[:, 3].mean())}); print(pts[-1], flush=True)
    json.dump(pts, open(os.path.join(OUT, "pareto_classic.json"), "w"), indent=1)


def test():
    prm = json.load(open(os.path.join(HERE, "m15_gate4b_params.json"))); pool = Pool(8)
    specs = {"A": ({"type": "abg"}, BASE), "C": ({"type": "poly"} if prm["C"]["which"] == "poly" else {"type": "abg"}, prm["C"]["cfg"]),
             "L_ridge": ({"type": "learned", "npz": os.path.join(OUT, "ridge.npz")}, prm["L_ridge"]["cfg"]), "L_mlp": ({"type": "learned", "npz": os.path.join(OUT, "mlp.npz")}, prm["L_mlp"]["cfg"]),
             "L_ridge_imu": ({"type": "learned", "npz": os.path.join(OUT, "ridge_imu.npz")}, prm["L_ridge_imu"]["cfg"]), "L_mlp_imu": ({"type": "learned", "npz": os.path.join(OUT, "mlp_imu.npz")}, prm["L_mlp_imu"]["cfg"])}
    res = {}
    for kind in TEST_KINDS:
        r = {n: np.array(pool.map(episode, [(kind, s, sp, c) for s in TEST_SEEDS])) for n, (sp, c) in specs.items()}; res[kind] = r; rng = np.random.default_rng(0)
        print(f"{kind:9s} " + " ".join(f"{n} {r[n][:,0].mean():.3f}(pe {np.nanmean(r[n][:,1]):.2f}, act {r[n][:,2].mean():.3f}, rev/s {r[n][:,3].mean():.2f}, pan-jerk {r[n][:,4].mean():.3f}, pan-rev/s {r[n][:,5].mean():.2f})" for n in r), flush=True)
        for n in ("C", "L_ridge", "L_mlp", "L_ridge_imu", "L_mlp_imu"):
            for ref in ("A",) + (("C",) if n != "C" else ()):
                d = r[n][:, 0] - r[ref][:, 0]; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
                print(f"   {n:8s} vs {ref}: {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{n}": v for k, r in res.items() for n, v in r.items()})


if __name__ == "__main__":
    c = sys.argv[1]; {"gen": gen, "fit": fit, "test": test, "pareto": pareto}.get(c, lambda: tune(c[-1]))()
