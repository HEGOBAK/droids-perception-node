"""AUDIT 2026-12-24 (finding 3b): which freshness gate reproduces the FIRMWARE, decided on rig logs only (open loop, no plant, no noise model).
Feeds each logged PRED trial's frames (capture time, e, validity) and logged IMU pan to sim PIPred under SIM_PRED_GATE old/fw and compares its
command with the logged theta_cmd. Logs: results/M15/rig_lat (PRED, LAT 0/60/120 ms, rand1/rand2) and results/M11b (PRED, 4 paths, placement 1).
    python3 audit_gate_replay.py [--json f]"""
import csv, glob, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
import sim
from baselines import PIPred, load_pred


E_REF = -0.0593   # tan(boresight)/tan(hfov) as firmware control.c:117 (measured: logged e - (cx-79.5)/79.5 on fresh ticks, sd 0.0004). The log writes e = 0 when the frame is stale, so e is rebuilt from cx


def load(path):
    S = []
    for r in csv.reader(l for l in open(path) if not l.startswith("#")):
        if len(r) >= 7 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except ValueError: continue
            if d.get("kind") == "sample": S.append(d)
    return S


def replay(S, gate):
    sim.GATE["pred"] = gate
    c = PIPred(**load_pred()); c.reset(); out = []; cap = -1.0; last_age = 1e9; e = 0.0; valid = False
    for d in S:
        now, age = d["time_s"], d["frame_age_ms"]
        if age is None: age = last_age + 20
        if age < last_age - 1: cap = now - age / 1000.0; e = (d["cx"] - 79.5) / 79.5 - E_REF if d["cx"] is not None else 0.0; valid = bool(d["target_valid"])
        last_age = age
        out.append(float(np.clip(c.track({"now": now, "frame": (cap, valid, e), "pan_meas": d["pan"], "pan_rate": 0.0}), -20, 20)))
    return np.array(out)


def stats(th, ref, t):
    k = t > t[0] + 8.0
    d = np.diff(th[k]); dr = np.diff(ref[k]); T = len(d) * 0.01 if False else (t[k][-1] - t[k][0])
    return dict(mean_abs_diff=float(np.mean(np.abs(th[k] - ref[k]))), big_per_s=float((np.abs(d) > 1.5).sum() / T), travel=float(np.abs(d).sum() / T),
                rig_big_per_s=float((np.abs(dr) > 1.5).sum() / T), rig_travel=float(np.abs(dr).sum() / T))


if __name__ == "__main__":
    groups = {f"M15 LAT {l} rand": sorted(glob.glob(f"../results/M15/rig_lat/s*_lat{l}/B01-rand*-PRED.csv")) for l in (0, 60, 120)}
    groups["M11b PRED (4 paths)"] = sorted(glob.glob("../results/M11b/B0*-*-PRED.csv"))
    res = {}
    print(f"{'group':22s} {'n':>3s} | {'gate':>4s} {'|py-rig| deg':>12s} {'big/s py':>9s} {'big/s rig':>9s} {'travel py':>9s} {'travel rig':>10s}")
    for name, files in groups.items():
        for gate in ("old", "fw"):
            rows = []
            for f in files:
                S = load(f)
                if len(S) < 500: continue
                t = np.array([d["time_s"] for d in S]); ref = np.array([d["theta_cmd"] for d in S]); rows.append(stats(replay(S, gate), ref, t))
            m = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}; res[f"{name}|{gate}"] = dict(m, n=len(rows))
            print(f"{name:22s} {len(rows):3d} | {gate:>4s} {m['mean_abs_diff']:12.3f} {m['big_per_s']:9.2f} {m['rig_big_per_s']:9.2f} {m['travel']:9.1f} {m['rig_travel']:10.1f}")
    if "--json" in sys.argv: json.dump(res, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
