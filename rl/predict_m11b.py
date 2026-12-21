"""Write-down of the sim's predictions (peak |pan|, RMS excl. first 3 s, travel deg/s) for PRED on the M11b envelope paths, fitted rig and play/delay corners.
python3 predict_m11b.py [runs/qX]  (adds RL)"""
import sys, os, json, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
import target_paths as tp
from sim import Rig, TRAIN, ResidualEnv, limit
from baselines import PIPred, load_pred
from to_npz import NumpyPolicy
PATHS = {"still6": ("still", dict(bearing=6)), "sine12": ("sine", dict(amp=12, freq=0.25)),
         "rand1": ("random", dict(amp=15, max_rate=40, seed=101)), "rand2": ("random", dict(amp=15, max_rate=40, seed=102))}
CORN = {"fit": {}, "play-30%": {"backlash": .7, "deadband": .7}, "play+30%": {"backlash": 1.3, "deadband": 1.3}, "delay+30%": {"disp": 1.3, "dead": 1.3, "imu_lag": 1.3}}
def mk(name):
    k, kw = PATHS[name]; p, _ = tp.make_path(k, 25, kw.get("bearing", 0), kw.get("amp", 15), kw.get("freq", .2), 2, kw.get("max_rate", 60), kw.get("seed"), 0.5, 0, 2.0 if name in ("still6", "sine12") else 0.0)
    return lambda t: float(p.bearing(t - 3.0)) if t >= 3.0 else 0.0   # 3 s countdown/rehome at 0 then the run
def run(name, scale, run_dir, seed):
    base = {k: (lo + hi) / 2 for k, (lo, hi) in TRAIN.items()}
    for k, m in scale.items(): base[k] *= m
    rig = Rig(base, mk(name), seed); pan, th, err = [], [], []; theta = 0.0
    if run_dir:
        cfg = json.load(open(run_dir + "/config.json")); cfg.pop("wide", None); env = ResidualEnv(**cfg); pol = NumpyPolicy(run_dir + "/policy.npz")
        env.reset(options={"kind": "still", "seed": 1}); env.rig = rig; env.theta = 0.0; obs = env.observe(rig.read())
        for _ in range(int((33 if name != "x" else 33) / 0.02)):
            pan.append(rig.pan); err.append(rig.err()); th.append(env.theta); obs, *_ = env.step([pol.residual(obs) / env.res_max])
    else:
        c = PIPred(**load_pred())
        for _ in range(int(33 / 0.02)):
            pan.append(rig.pan); err.append(rig.err()); theta = limit(c.track(rig.read()), theta); th.append(theta); rig.step(theta)
    pan, err, th = map(np.array, (pan, err, th)); k = np.arange(len(pan)) * 0.02 >= 6.0   # run starts at 3 s; drop first 3 s of the run
    return np.abs(pan).max(), np.sqrt(np.mean(err[k] ** 2)), np.abs(np.diff(th[k])).sum() / (k.sum() * 0.02)
if __name__ == "__main__":
    rd = sys.argv[1] if len(sys.argv) > 1 else None
    for n in PATHS:
        for c, sc in CORN.items():
            r = [run(n, sc, None, s) for s in range(3)]; line = f"{n:7s} {c:10s} PRED peak {max(x[0] for x in r):5.1f} rms {np.mean([x[1] for x in r]):4.2f} travel {np.mean([x[2] for x in r]):5.1f}"
            if rd: q = [run(n, sc, rd, s) for s in range(3)]; line += f" | RL peak {max(x[0] for x in q):5.1f} rms {np.mean([x[1] for x in q]):4.2f} travel {np.mean([x[2] for x in q]):5.1f}"
            print(line)
