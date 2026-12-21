"""M11b rig-log replay gate: the target paths that were really on the screen in the M11 PRED trials (results/M11/B*-{sine15,rand1,rand2,still8}-PRED.csv)
are replayed through the sim with (a) PRED and (b) PRED + the residual policy, at the fitted rig and at +-30 % play / delay corners.
Prints sim-vs-rig PRED RMS (fidelity) and the paired RL - PRED difference.   python3 replay_gate_m11b.py runs/v4"""
import glob, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
from analyze_sysid import Log
from analyze_tracking import bearing_at
from sim import Rig, TRAIN, ResidualEnv, limit
from baselines import PIPred, load_pred
from to_npz import NumpyPolicy

CORNERS = {"fit": {}, "play-30%": {"backlash": 0.7, "deadband": 0.7}, "play+30%": {"backlash": 1.3, "deadband": 1.3},
           "delay-30%": {"disp": 0.7, "dead": 0.7, "imu_lag": 0.7}, "delay+30%": {"disp": 1.3, "dead": 1.3, "imu_lag": 1.3}}


def load(path):
    log = Log(path)
    run = log.fphase == "run"
    t_run = log.to_device(log.ft[run][[0, -1]])
    t0 = log.t[0]
    screen = lambda t_dev: float(bearing_at(log.ft, log.fb, log.to_host(np.array([t_dev])))[0])
    keep = (log.t >= t_run[0] + 3.0) & (log.t <= t_run[1])
    return log, t0, screen, t_run, keep


def sim(log, t0, screen, params, ctrl, run_dir=None, seed=1):
    rig = Rig(params, lambda t: screen(t0 + t), seed=seed)
    rig.x = rig.pan = rig.pan_prev = float(log.pan[0])
    n = len(log.t)
    pan, theta = [], float(log.theta[0])
    if run_dir:
        cfg = json.load(open(run_dir + "/config.json")); cfg.pop("wide", None)
        env = ResidualEnv(**cfg); pol = NumpyPolicy(run_dir + "/policy.npz")
        env.reset(options={"kind": "still", "seed": 1}); env.rig = rig
        env.theta = theta; obs = env.observe(rig.read())
        for _ in range(n):
            pan.append(rig.pan)
            obs, *_ = env.step([pol.residual(obs) / env.res_max])
    else:
        for _ in range(n):
            pan.append(rig.pan)
            theta = limit(ctrl.track(rig.read()), theta); rig.step(theta)
    return np.array(pan)


def main(run_dir):
    base = {k: (lo + hi) / 2 for k, (lo, hi) in TRAIN.items()}
    files = sorted(glob.glob(os.path.join(HERE, "..", "results", "M11", "B*-PRED.csv")))
    res = {}
    for f in files:
        name = os.path.basename(f).split("-")[1]
        log, t0, screen, t_run, keep = load(f)
        truth = np.array([screen(t) for t in log.t])
        rig_rms = float(np.sqrt(np.nanmean((truth - log.pan)[keep] ** 2)))
        for cname, scale in CORNERS.items():
            p = dict(base)
            for k, m in scale.items():
                p[k] = base[k] * m
            pb = sim(log, t0, screen, p, PIPred(**load_pred()))
            pc = sim(log, t0, screen, p, None, run_dir)
            rb = float(np.sqrt(np.nanmean((truth - pb)[keep] ** 2))); rc = float(np.sqrt(np.nanmean((truth - pc)[keep] ** 2)))
            res.setdefault((name, cname), []).append((rig_rms, rb, rc))
    print(f"{'path':8s} {'rig':10s} n  rigPRED  simPRED  simRL   RL-PRED   % of PRED")
    for (name, cname), v in res.items():
        a = np.array(v); d = a[:, 2] - a[:, 1]
        print(f"{name:8s} {cname:10s} {len(a)}  {a[:,0].mean():6.2f}  {a[:,1].mean():7.2f}  {a[:,2].mean():6.2f}  {d.mean():+7.2f}   {100*d.mean()/a[:,1].mean():+6.1f}%")


if __name__ == "__main__":
    main(sys.argv[1])
