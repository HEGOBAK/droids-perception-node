"""M15 gate 2 offline: (2a) IMU noise in the M8 REV log, (2b) replay recorded theta_cmd through the sim plant and compare W_rev/gain (docs/M15/GATE1_PREREG.md, Gate 2).
    python m15_gate2_replay.py [deadband backlash gain dead]   (overrides for exploration; the registered run uses none)
"""
import csv, json, os, sys
import numpy as np
from sim import Rig, DT, limit

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "..", "results", "M8", "still-nomode-rev-20261220-115731.csv")


def load(f):
    out = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except Exception: continue
            if d.get("kind") == "sample": out.append((d["time_s"], d["theta_cmd"], d["pan"]))
    return np.array(out)


def rev_est(t, theta, pan):
    """Same estimator as host/analyze_sysid.py rev(): returns (W_rev, gain, drift, levels_used)."""
    change = np.flatnonzero(np.diff(theta) != 0) + 1
    bounds = np.concatenate([[0], change, [len(theta)]]); levels = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b - a >= 5: levels.append((theta[a], float(np.mean(pan[b - 5:b])), t[b - 1] - t[0]))
    th, pa, tl = (np.array([x[i] for x in levels]) for i in range(3))
    direction = np.sign(np.diff(th)); moved = np.diff(pa) * direction > 0.5 * np.abs(np.diff(th)); small = np.abs(np.diff(th)) < 1.0
    use = moved & small & np.concatenate([[False], (moved & small)[:-1]]); up, down = use & (direction > 0), use & (direction < 0)
    x, y, both = th[1:], pa[1:], up | down
    A = np.column_stack([x[both], up[both].astype(float), down[both].astype(float), tl[1:][both]])
    g, cu, cd, dr = np.linalg.lstsq(A, y[both], rcond=None)[0]
    return float((cd - cu) / g), float(g), float(dr), int(use.sum()), int(up.sum()), int(down.sum())


def sim_pan(t, theta, plant):
    """Feed the recorded commands (10 ms samples) to the sim plant; sim ticks are 20 ms, so each command is held 2 samples."""
    m = json.load(open(os.path.join(HERE, "measured.json")))["params"]
    p = {k: v["value"] for k, v in m.items() if v.get("value") is not None}
    p.update(plant); rig = Rig(dict(p, period=1e9, hidden=0.0, hidden_jitter=0.0, proc=0.0, drop=0.0, noise_e=0.0, hfov=22.0, boresight=0.0, gyro_bias=0.0, rig_noise=0.0, noise_v=0.0, disp=0.0, imu_lag=0.0), lambda tt: 0.0, 1)
    out = np.zeros(len(t)); rig.pan = rig.x = float(0.0)
    for i in range(0, len(t) - 1, 2):
        rig.step(theta[i]); out[i] = out[i + 1] = rig.pan
    out[-1] = out[-2]; return out


def main():
    a = load(LOG); t, th, pan = a[:, 0], a[:, 1], a[:, 2]
    # 2a: IMU noise on the rig. Hold segments = runs of >=50 samples (0.5 s) with constant command.
    ch = np.flatnonzero(np.diff(th) != 0) + 1; bd = np.concatenate([[0], ch, [len(th)]]); res = []
    for s, e in zip(bd[:-1], bd[1:]):
        if e - s >= 50:
            seg = pan[s + 30:e]                     # skip the first 0.3 s of the move
            if len(seg) > 10: res.append(np.diff(seg))
    d = np.concatenate(res); mad = 1.4826 * np.median(np.abs(d - np.median(d)))
    nz = np.abs(np.diff(pan)); nz = nz[nz > 0]
    print(f"2a IMU: sample-to-sample noise (MAD sigma over hold segments) {mad:.4f} deg; smallest nonzero step {nz.min():.4f} deg; samples {len(pan)} hold segs {len(res)}")
    print("2a criterion: <= 0.1 deg ->", "PASS" if mad <= 0.1 else "FAIL")
    wr, gr, drr, n, nu, nd = rev_est(t, th, pan)
    print(f"RIG  W_rev {wr:.3f} gain {gr:.3f} drift {drr:.4f} (levels {n}: up {nu} down {nd})")
    ov = [float(x) for x in sys.argv[1:]]
    plant = {} if not ov else dict(zip(("deadband", "backlash", "gain", "dead"), ov))
    sp = sim_pan(t, th, plant)
    ws, gs, drs, n2, _, _ = rev_est(t, th, sp)
    print(f"SIM  W_rev {ws:.3f} gain {gs:.3f} drift {drs:.4f} (levels {n2}) plant overrides {plant}")
    ok = abs(ws - wr) <= 0.3 and abs(gs - gr) <= 0.1
    print(f"2b criterion |dW|<=0.3 and |dg|<=0.1 -> dW {ws-wr:+.3f} dg {gs-gr:+.3f} ->", "FAITHFUL" if ok else "NOT FAITHFUL")


if __name__ == "__main__":
    main()
