"""AUDIT 2026-12-24 (finding 3): servo slack of the sim plant vs the rig, same estimator on both.
    python3 audit_plant_slack.py [--json out.json]
Rig: the three M8 reversal logs (results/M10/m8re). Sim: the recorded theta_cmd is replayed through sim.Rig and BOTH pan traces go
through host/analyze_m8.rev (stairs, up vs down, median over cycles -> W_rev, servo gain). Nothing about the sim is tuned here."""
import argparse, copy, glob, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
import analyze_m8 as m8
from m8_sync import Run
from sim import Rig, DT

LOGS = sorted(glob.glob(os.path.join(HERE, "..", "results", "M10", "m8re", "still-nomode-rev-r*.csv")))
PLANTS = {                                         # (deadband, backlash, gain); everything else from measured.json
    "old measured.json (2.0/2.0/1.26)": (2.0, 2.0, 1.26),
    "R1 'G' (0.425/0.85/1.26)": (0.425, 0.85, 1.26),
    "split 1.0/1.0": (1.0, 1.0, 1.26),
    "split 0.5/0.5": (0.5, 0.5, 1.26),
    "split 0.2/0.8": (0.2, 0.8, 1.26),
    "split 0.8/0.2": (0.8, 0.2, 1.26),
}


def base_params():
    m = json.load(open(os.path.join(HERE, "measured.json")))["params"]
    p = {k: v["value"] for k, v in m.items() if v.get("value") is not None}
    return dict(p, period=1e9, hidden=0.0, hidden_jitter=0.0, proc=0.0, drop=0.0, noise_e=0.0, hfov=22.0, boresight=0.0,
                gyro_bias=0.0, rig_noise=0.0, noise_v=0.0, disp=0.0, imu_lag=0.0)


def sim_pan(run, plant, gain_override=None):
    t, th = run.t, run.col("theta_cmd")
    p = dict(base_params(), deadband=plant[0], backlash=plant[1], gain=plant[2] if gain_override is None else gain_override)
    rig = Rig(p, lambda tt: 0.0, 1)
    ticks = np.arange(t[0], t[-1], DT); pan = np.zeros(len(ticks))
    idx = np.clip(np.searchsorted(t, ticks, side="right") - 1, 0, len(t) - 1)
    for k, i in enumerate(idx):
        c = th[i] if np.isfinite(th[i]) else 0.0
        rig.step(c); pan[k] = rig.pan
    j = np.clip(np.searchsorted(ticks, t, side="right") - 1, 0, len(ticks) - 1)
    return pan[j]


class SimRun:
    """A Run whose 'pan' column is replaced (everything else, incl. test mask and sent lines, is the rig log's)."""
    def __init__(self, run, pan): self.r, self.pan = run, pan
    def __getattr__(self, k): return getattr(self.r, k)
    def col(self, name, dtype=float): return self.pan if name == "pan" else self.r.col(name, dtype)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); a = ap.parse_args()
    out = {"rig": {}, "sim": {}}
    runs = [Run(p) for p in LOGS]
    print(f"{len(runs)} rig REV logs")
    for r in runs:
        w = m8.rev(r); out["rig"][os.path.basename(r.path)] = w
        print(f"RIG {os.path.basename(r.path):45s} W_rev {w['W_rev_deg']:.3f}  gain {w['servo_gain']:.3f}  cycles {w['n_cycles']}")
    for name, pl in PLANTS.items():
        ws, gs = [], []
        for r in runs:
            w = m8.rev(SimRun(r, sim_pan(r, pl))); ws.append(w["W_rev_deg"]); gs.append(w["servo_gain"])
        out["sim"][name] = dict(W_rev=ws, gain=gs)
        print(f"SIM {name:36s} W_rev {np.round(ws, 3)} mean {np.mean(ws):.3f}   gain {np.round(gs, 3)}")
    rw = np.mean([v["W_rev_deg"] for v in out["rig"].values()]); print(f"rig mean W_rev {rw:.3f}")
    if a.json: json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
