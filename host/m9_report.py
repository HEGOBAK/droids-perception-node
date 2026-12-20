"""M9 short metrics. For each log: RMS/bias of (bearing - pan) after --skip s, and the PRED rows' w stats.
    .venv/bin/python host/m9_report.py results/M9/*.csv [--skip 8]
"""
import argparse, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import analyze_tracking as at


def pred_rows(path, t0, t1):
    """PRED,t_s,pan,pan_at,w,v,w_pred,e_p text rows -> array; trial time from the CSV's trial_t column."""
    import csv
    out = []
    for r in csv.reader(l for l in open(path) if not l.startswith("#")):
        if len(r) >= 7 and r[3] == "serial" and r[6].startswith("PRED,"):
            try:
                tt = float(r[1]); f = [float(x) for x in r[6].split(",")[1:]]
            except ValueError:
                continue
            if t0 <= tt <= t1 and tt == tt:
                out.append([tt, float(r[4])] + f)           # trial_t, bearing, t_s, pan, pan_at, w, v, w_pred, e_p
    return np.array(out)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("logs", nargs="+"); ap.add_argument("--skip", type=float, default=8.0)
    a0 = ap.parse_args()
    for path in a0.logs:
        a = at.parse_args([path, "--pan", "pan", "--valid-col", "pan_valid", "--skip", str(a0.skip), "--no-plot"])
        r = at.tracking_error(path, a)
        v = r["valid"]; e = r["err"][v]
        s = f"{os.path.basename(path)[:60]}: RMS {r['rms']:.2f} bias {r['mean']:+.2f} p95 {r['p95']:.1f} max {r['max']:.1f} valid {r['valid_pct']:.0f}%"
        P = pred_rows(path, a0.skip, 1e9)
        if len(P):
            s += f" | w-bearing mean {np.mean(P[:,5]-P[:,1]):+.2f} std {np.std(P[:,5]-P[:,1]):.2f}, v max {np.max(np.abs(P[:,6])):.1f}"
        print(s)
main()
