"""Open-loop replay of a logged rig trial: feed the logged frames (capture time, e) and pan to rl/baselines.PIPred and compare its command with the logged theta_cmd.
python3 replay_rig_inputs.py results/M11b_smoke/B01-sine12-PRED.csv"""
import sys, os, csv, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "rl"))
from baselines import PIPred, load_pred

def load(path):
    S = []
    for r in csv.reader(l for l in open(path) if not l.startswith("#")):
        if len(r) >= 7 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except ValueError: continue
            if d["kind"] == "sample": S.append(d)
    return S

def replay(S, **kw):
    c = PIPred(**{**load_pred(), **kw}); out = []; cap = -1.0; last_age = 1e9; frame_e = 0.0; valid = False
    for d in S:
        now, age = d["time_s"], d["frame_age_ms"]
        if age < last_age - 1: cap = now - age / 1000.0; frame_e = d["e"]; valid = bool(d["target_valid"])   # a new frame arrived: age dropped
        last_age = age
        fresh = bool(d["target_fresh"])
        s = {"now": now, "frame": (cap, valid and fresh, frame_e), "pan_meas": d["pan"], "pan_rate": 0.0}
        out.append(c.track(s))
    return np.array(out)

if __name__ == "__main__":
    S = load(sys.argv[1]); th = np.array([d["theta_cmd"] for d in S]); t = np.array([d["time_s"] for d in S]); k = t > t[0] + 12
    for db in (0.0, 0.5):
        out = replay(S, db=db); sl = np.clip(out, -20, 20)
        dd = np.diff(sl[k]); print(f"python db={db}: big/s {(np.abs(dd) > 1.5).sum() / (len(dd) * .02):.1f} tv {np.abs(dd).sum() / (len(dd) * .02):.1f} | mean|py-rig| {np.abs(sl[k] - th[k]).mean():.2f}")
    dd = np.diff(th[k]); print(f"rig firmware: big/s {(np.abs(dd) > 1.5).sum() / (len(dd) * .02):.1f} tv {np.abs(dd).sum() / (len(dd) * .02):.1f}")
