"""M11b smoke report: per trial peak |pan| in the run, kick (max |pan| before the countdown, with the previous mode), 1-s command travel, LIMP; RMS per path from analyze_trials.
python3 host/smoke_report.py results/M11b_smoke_q2"""
import json, os, sys, glob, subprocess
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..", "rl")]
sys.path.insert(0, "/private/tmp/claude-501/s/395574780289/scratchpad")
from analyze_sysid import Log
from summ import summ
d = sys.argv[1]; m = json.load(open(os.path.join(d, "manifest.json"))); prev = None; rows = []
for p in m["plan"]:
    f = os.path.join(d, p["file"])
    if not os.path.exists(f): prev = p["mode"]; continue
    l = Log(f); run = l.fphase == "run"; cd = l.fphase == "countdown"
    t0 = l.to_device(l.ft[run][[0]])[0]; tc = l.to_device(l.ft[cd][[0]])[0]
    s = summ(f)
    rows.append((p["path"], p["mode"], prev, float(np.abs(l.pan[(l.t >= t0) & (l.t <= t0 + 30)]).max()), float(np.abs(l.pan[l.t < tc]).max()), s["rms"], s["tv_mean"], s["limp"]))
    prev = p["mode"]
print(f"{'path':7s} {'mode':5s} {'prev':5s} peak  kick  rawRMS  travel LIMP")
for r in sorted(rows): print(f"{r[0]:7s} {r[1]:5s} {str(r[2]):5s} {r[3]:4.1f} {r[4]:5.1f} {r[5]:6.2f} {r[6]:6.1f} {r[7]}")
