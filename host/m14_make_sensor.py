"""Build the empirical blur sensor for the sim (rl/m14_gate2a.py) from a gate-1 run with FROZEN parameters.
usage: m14_make_sensor.py results/M14/gate1/auto_run1 rl/blur_sensor_run1.npz"""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import m14_gate1_analyze as A
d, out = sys.argv[1], sys.argv[2]
fz = json.load(open(os.path.join(HERE, "..", "results", "M14", "gate1", "frozen_from_run1.json")))
res = A.analyze(d, fz["base"], fz)
G = A.LAST_ROWS
T, pxd = fz["T_eff_s"], fz["px_per_deg"]
speed = np.array([r["speed"] for r in G]); v = np.array([r["v"] for r in G])
vhat = np.array([r["Lx"] / (T * pxd) for r in G])
sgn_ok = np.array([np.sign(r["sxy"]) * fz["dir_sign"]["sxy"] == np.sign(r["vs"]) if r["speed"] > 0 else False for r in G])
np.savez(out, speed=speed, v=v, vhat=vhat, sign_ok=sgn_ok, source=d)
print("saved", out, len(G), "frames; error sd per bin:", {int(s): round(float(np.std((vhat - v)[speed == s])), 2) for s in sorted(set(speed))})
