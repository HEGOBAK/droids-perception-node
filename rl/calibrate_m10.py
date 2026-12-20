"""M10 T2: replay the 3 usable M9 PI runs (r1) and the 3 PRED runs through the sim, sweep the poorly identified rig parameters.
    python3 calibrate_m10.py            -> prints a table, writes ../results/M10/calibration.json"""
import glob, itertools, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import TRAIN
from baselines import PI, PIPred, TUNED
from sim_vs_real import replay
M9 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results", "M9")
RUNS = {"sine": "sine-%s-%s-sine025-r1-*", "random": "random-%s-%s-random1-r1-*", "still": "still-%s-%s-still-r1-*"}
REAL_PI = {"sine": 6.70, "random": 2.40, "still": 1.13}


def run(params, mode, kinds=("sine", "random", "still")):
    out = {}
    for k in kinds:
        f = glob.glob(os.path.join(M9, RUNS[k] % (mode.upper(), mode.lower())))[0]
        r = replay(f, PI() if mode == "PID" else PIPred(**TUNED), params)
        out[k] = (r["rms_real"], r["rms_sim"], r["rms_diff"])
    return out


if __name__ == "__main__":
    mid = {k: (lo + hi) / 2 for k, (lo, hi) in TRAIN.items()}
    rows = []
    for tau, bl, gain, proc in itertools.product([0.008, 0.020, 0.033], [0.2, 1.0, 2.0], [0.93, 1.0], [0.058, 0.080]):
        p = dict(mid, tau=tau, backlash=bl, gain=gain, proc=proc)
        r = run(p, "PID", ("sine", "random"))
        rows.append(dict(tau=tau, backlash=bl, gain=gain, proc=proc, sine=r["sine"][1], random=r["random"][1],
                         diff=(r["sine"][2] + r["random"][2]) / 2))
    rows.sort(key=lambda x: abs(x["sine"] - 6.70) / 6.70 + abs(x["random"] - 2.40) / 2.40)
    for x in rows[:8]:
        print({k: round(v, 3) for k, v in x.items()})
    print("real sine 6.70 random 2.40; default mid:", run(mid, "PID"))
    json.dump(rows, open(os.path.join(M9, "..", "M10", "calibration.json"), "w"), indent=1)
