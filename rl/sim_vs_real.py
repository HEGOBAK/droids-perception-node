"""Replay a real logged run through the simulator and overlay the pan angles: is the sim close to the rig?

    python3 sim_vs_real.py ../results/M9/sine-PID-xxx.csv                      # controller from the log's mode
    python3 sim_vs_real.py LOG.csv --controller pipred
    python3 sim_vs_real.py LOG.csv --controller rl --run runs/main

The target path is the one that was really on the screen (the log's frame rows, converted to the
ESP32's clock like analyze_tracking.py does). The rig parameters are the middle of the ranges in
sim.TRAIN, i.e. the measured values when measured.json exists. Output: RMS error real vs sim and a
plot plots/sim_vs_real-<name>.png. If the two pan curves look alike, the sim is good enough to train on.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
try:
    from analyze_sysid import Log                     # in the repo: host/analyze_sysid.py
except ImportError:
    from analyze_sysid import Log                     # host/analyze_sysid.py
from analyze_tracking import bearing_at                # noqa: E402
from sim import Rig, TRAIN, DT, limit                  # noqa: E402
from baselines import PI, PIPred, TUNED                # noqa: E402

MODES = {"PID": "pi", "PI": "pi", "PRED": "pipred", "PIPRED": "pipred", "RL": "rl"}


class RLController:
    """Base controller + exported policy, for the replay (same order as ResidualEnv)."""

    def __init__(self, run):
        from sim import ResidualEnv
        from to_npz import NumpyPolicy
        self.env = ResidualEnv(**json.load(open(os.path.join(run, "config.json"))))
        self.policy = NumpyPolicy(os.path.join(run, "policy.npz"))

    def reset(self):
        env = self.env
        env.base.reset(), env.predictor.reset()
        env.theta, env.residual, env.e_prev, env.e_now, env.last_capture = 0.0, 0.0, 0.0, 0.0, -1.0

    def track(self, s):
        obs = self.env.observe(s)
        cmd = self.env.base.track(s) + self.policy.residual(obs)
        self.env.theta = limit(cmd, self.env.theta)      # remember theta_prev for the next observation
        return cmd


def replay(path, controller, params=None):
    log = Log(path)
    params = params or {k: (lo + hi) / 2 for k, (lo, hi) in TRAIN.items()}
    t0 = log.t[0]
    screen = lambda t_dev: float(bearing_at(log.ft, log.fb, log.to_host(np.array([t_dev])))[0])
    rig = Rig(params, lambda t: screen(t0 + t), seed=1)
    rig.x = rig.pan = rig.pan_prev = float(log.pan[0])   # start where the real turntable was
    controller.reset()
    theta, sim_pan = float(log.theta[0]), []
    for _ in range(len(log.t)):
        sim_pan.append(rig.pan)
        theta = limit(controller.track(rig.read()), theta)
        rig.step(theta)
    run = log.fphase == "run"
    t_run = log.to_device(log.ft[run][[0, -1]])
    keep = (log.t >= t_run[0]) & (log.t <= t_run[1])
    truth = np.array([screen(t) for t in log.t])
    real_err, sim_err = (truth - log.pan)[keep], (truth - np.array(sim_pan))[keep]
    return {"t": log.t[keep] - t_run[0], "truth": truth[keep], "real": log.pan[keep], "sim": np.array(sim_pan)[keep],
            "rms_real": float(np.sqrt(np.nanmean(real_err ** 2))), "rms_sim": float(np.sqrt(np.nanmean(sim_err ** 2))),
            "rms_diff": float(np.sqrt(np.nanmean((log.pan[keep] - np.array(sim_pan)[keep]) ** 2))), "meta": log.meta}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--controller", choices=["pi", "pipred", "rl"], help="default: from the log's mode")
    ap.add_argument("--run", default=os.path.join("runs", "main"), help="RL run folder (for --controller rl)")
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args(argv)
    log_mode = (Log(a.log).meta.get("mode") or "PID").upper()
    kind = a.controller or MODES.get(log_mode, "pi")
    ctrl = {"pi": PI, "pipred": lambda: PIPred(**TUNED), "rl": lambda: RLController(a.run)}[kind]()
    r = replay(a.log, ctrl)
    print(f"{a.log}: controller {kind}, path {r['meta'].get('path')}")
    print(f"  RMS error  real {r['rms_real']:.2f} deg   sim {r['rms_sim']:.2f} deg   "
          f"RMS(real pan - sim pan) {r['rms_diff']:.2f} deg")
    if not a.no_plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
        ax[0].plot(r["t"], r["truth"], "k", lw=2, label="target bearing (screen)")
        ax[0].plot(r["t"], r["real"], label="real pan (IMU)")
        ax[0].plot(r["t"], r["sim"], "--", label="sim pan")
        ax[1].plot(r["t"], r["truth"] - r["real"], label=f"real error (RMS {r['rms_real']:.2f})")
        ax[1].plot(r["t"], r["truth"] - r["sim"], "--", label=f"sim error (RMS {r['rms_sim']:.2f})")
        ax[0].set_ylabel("angle (deg)"), ax[1].set_ylabel("error (deg)"), ax[1].set_xlabel("time (s)")
        for x in ax:
            x.grid(alpha=0.3), x.legend(fontsize=8)
        os.makedirs("plots", exist_ok=True)
        out = os.path.join("plots", "sim_vs_real-" + os.path.splitext(os.path.basename(a.log))[0] + ".png")
        fig.tight_layout(), fig.savefig(out, dpi=120)
        print("  plot ->", out)
    return r


if __name__ == "__main__":
    main()
