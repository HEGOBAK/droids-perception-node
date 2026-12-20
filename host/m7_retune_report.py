"""Short metrics for an M7 re-tune run: RMS, bias, error trend (drift), % clamped, % valid.
    .venv/bin/python host/m7_retune_report.py results/M7_retune/*.csv [--skip 4]
"""
import argparse, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import analyze_tracking as at


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("logs", nargs="+"); ap.add_argument("--skip", type=float, default=4.0)
    a0 = ap.parse_args()
    for path in a0.logs:
        a = at.parse_args([path, "--pan", "pan", "--valid-col", "pan_valid", "--skip", str(a0.skip), "--no-plot"])
        r = at.tracking_error(path, a)
        log = at.aligned_log(path, a)
        _, rows = at.read_log(path)
        dr = at.device_rows(rows, at.find_columns(rows, a.columns), a.prefix)
        run0, run1 = log["run"]
        t = log["t"]; keep = (t >= run0 + a0.skip) & (t <= run1)
        clamped = np.array([d.get("clamped", 0) for d in dr])[keep]
        v = r["valid"]; t_s = r["t"][v]; e = r["err"][v]
        slope = np.polyfit(t_s, e, 1)[0] * 60
        print(f"{os.path.basename(path)}: RMS {r['rms']:.2f} deg  bias {r['mean']:+.2f}  RMS(no bias) {np.sqrt(np.mean((e-e.mean())**2)):.2f}  "
              f"p95 {r['p95']:.1f}  max {r['max']:.1f}  drift {slope:+.2f} deg/min  clamped {100*np.mean(clamped):.1f}%  valid {r['valid_pct']:.0f}%  "
              f"pan range [{np.min(r['pan'][v]):.1f},{np.max(r['pan'][v]):.1f}]")
main()
