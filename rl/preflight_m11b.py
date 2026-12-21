"""M11b pre-flight: replay the real screen paths (results/M11/B*-PRED.csv, same 4 protocol paths) through the sim with PRED and PRED+residual at the
play/delay/gain corners. Reports the PEAK |pan| per path x corner (worst of all logs) and the margin to the 22 deg LIMP cutoff.   python3 preflight_m11b.py runs/q1"""
import glob, os, sys
import numpy as np
from replay_gate_m11b import *
CORN = dict(CORNERS); CORN.update({"gain-15%": {"gain": 0.85}, "gain+15%": {"gain": 1.15}})
CUT, NEED = 22.0, 2.0
def main(run_dir):
    base = {k: (lo + hi) / 2 for k, (lo, hi) in TRAIN.items()}
    peaks = {}
    for f in sorted(glob.glob(os.path.join(HERE, "..", "results", "M11", "B*-PRED.csv"))):
        name = os.path.basename(f).split("-")[1]
        log, t0, screen, t_run, keep = load(f)
        for cname, scale in CORN.items():
            p = dict(base)
            for k, m in scale.items(): p[k] = base[k] * m
            pb = sim(log, t0, screen, p, PIPred(**load_pred())); pc = sim(log, t0, screen, p, None, run_dir)
            e = peaks.setdefault((name, cname), [0, 0, 0]); e[0] = max(e[0], np.abs(log.pan).max()); e[1] = max(e[1], np.abs(pb).max()); e[2] = max(e[2], np.abs(pc).max())
    bad = 0
    print(f"{'path':8s} {'corner':10s} rigPRED  simPRED  simRL   margin(RL)  (cutoff {CUT}, need >= {NEED})")
    for (n, c), (r, b, x) in peaks.items():
        ok = CUT - x >= NEED; bad += not ok
        print(f"{n:8s} {c:10s} {r:6.1f}  {b:7.1f}  {x:6.1f}  {CUT-x:+6.1f} {'ok' if ok else 'FAIL'}")
    print("cells failing margin:", bad, "of", len(peaks))
main(sys.argv[1])
