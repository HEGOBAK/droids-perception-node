"""AUDIT R5 one-shot evaluation (docs/AUDIT/R5_PREREG.md). python audit_r5_eval.py runs/r5_sX"""
import os, sys, json
os.environ["SIM_PRED_GATE"] = "fw"
import numpy as np
from multiprocessing import Pool
import sim, audit_r1 as a
from sim import ResidualEnv, WIDE
from to_npz import NumpyPolicy
FIT = dict(WIDE, _mode="test", backlash=(0.3, 1.8), deadband=(0.2, 1.0), gain=(1.0, 1.4), rig_noise=(0.1, 0.4))

def run(args):
    run_dir, name, seed, use_rl = args
    sim.GATE["pred"] = "fw"
    cfg = json.load(open(os.path.join(run_dir, "config.json"))); cfg.pop("wide", None)
    env = ResidualEnv(**cfg); pol = NumpyPolicy(os.path.join(run_dir, "policy.npz"))
    if name == "heldout":
        obs, _ = env.reset(options={"kind": "random", "seed": seed, "ranges": FIT})
    else:
        obs, _ = env.reset(options={"kind": "still", "seed": seed, "ranges": None})
        env.rig.p.update(a.g.PLANTS["G"]); env.rig.p["rig_noise"] = 0.2; env.rig.path = a.path_of(name)
    er, th = [], []
    for _ in range(1500):
        act = [pol.residual(obs) / env.res_max] if use_rl else [0.0]
        obs, _, _, _, info = env.step(act); er.append(info["err"]); th.append(env.theta)
    e = np.abs(np.array(er[150:])); return float(np.sqrt(np.mean(e ** 2))), float(np.mean(np.abs(np.diff(th[150:]))))

def boot(d):
    r = np.random.default_rng(0); m = r.choice(d, (10000, len(d))).mean(1); return d.mean(), np.percentile(m, 2.5), np.percentile(m, 97.5)

if __name__ == "__main__":
    rd = sys.argv[1]; pool = Pool(6); out = {}
    seeds = range(300000, 300200)
    for name in ("rand1", "rand2", "sine12", "still6", "heldout"):
        P = np.array(pool.map(run, [(rd, name, s, False) for s in seeds])); R = np.array(pool.map(run, [(rd, name, s, True) for s in seeds]))
        d = R[:, 0] - P[:, 0]; m, lo, hi = boot(d); out[name] = dict(pred=P[:, 0].mean(), rl=R[:, 0].mean(), diff=m, lo=lo, hi=hi, travel_ratio=R[:, 1].mean() / max(P[:, 1].mean(), 1e-9), paired=d.tolist())
        print(f"{name:8s} PRED {P[:,0].mean():.3f} RL {R[:,0].mean():.3f} diff {m:+.3f} [{lo:+.3f},{hi:+.3f}] travel RL/PRED {out[name]['travel_ratio']:.2f}", flush=True)
    mv = np.concatenate([out[n]["paired"] for n in ("rand1", "rand2", "sine12")]); m, lo, hi = boot(mv)
    print(f"POOLED moving 3 paths: {m:+.3f} [{lo:+.3f},{hi:+.3f}]")
    os.makedirs("../results/AUDIT", exist_ok=True); json.dump({k: {kk: vv for kk, vv in v.items() if kk != 'paired'} for k, v in out.items()}, open("../results/AUDIT/r5_eval_" + os.path.basename(rd) + ".json", "w"), indent=1)
