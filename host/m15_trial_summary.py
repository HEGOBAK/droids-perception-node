"""M15: per-trial summary of a run_trials session: RMS (as protocol), bias-removed RMS, pan range, limp flag. python host/m15_trial_summary.py <session dir>..."""
import json, os, sys, types
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_tracking as at
for sess in sys.argv[1:]:
    man = json.load(open(os.path.join(sess, "manifest.json"))); p = man["protocol"]
    targs = types.SimpleNamespace(pan="pan", time_col="time_s", valid_col=None, columns=None, prefix="LOG,", pan_sign=1.0, pan_offset=0.0, skip=p.get("discard_s", 0), display_lag_ms=0.0)
    for t in man["plan"]:
        f = os.path.join(sess, t["file"])
        if not os.path.exists(f): continue
        r = at.tracking_error(f, targs, None); limp = any("LIMP" in l for l in open(f, errors="ignore"))
        e = np.asarray(r.get("err", [])) if "err" in r else None
        print(f"{os.path.basename(sess)} {t['file']:28s} rms {r['rms']:.3f} p95 {r['p95']:.2f} mean {r['mean']:+.2f} valid {r['valid_pct']:.0f}% n {r['n']} limp {limp}")
