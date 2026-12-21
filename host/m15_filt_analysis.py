"""M15 gate 8 analysis (docs/M15/GATE1_PREREG.md Gate 8): per trial drift-corrected RMS E, turntable jerk S3 (IMU pan, 20 ms grid), command activity S1; BANK (FILT 1) and ABGsm (FILT 2) vs shipped (FILT 0) per block."""
import csv, glob, json, os, sys, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import analyze_tracking as at, analyze_trials as an

ROOT = os.path.join(HERE, "..", "results", "M15", "rig_filt")
order = [0, 1, 2, 0, 2, 1, 0, 1, 2]
def s_metrics(f, discard=3.0):
    rows = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except Exception: continue
            if d.get("kind") == "sample": rows.append((d["time_s"], d["theta_cmd"], d["pan"]))
    a = np.array(rows); a = a[a[:, 0] > a[0, 0] + 6.0]
    t = np.arange(a[0, 0] + discard, a[-1, 0] - 1.0, 0.02)
    pan = np.interp(t, a[:, 0], a[:, 2]); th = np.interp(t, a[:, 0], a[:, 1])
    return float(np.sqrt(np.mean(np.diff(pan, 2) ** 2))), float(np.mean(np.abs(np.diff(th))))
res = {}
for i, f in enumerate(order, 1):
    sess = os.path.join(ROOT, f"s{i}_filt{f}")
    if not os.path.exists(os.path.join(sess, "manifest.json")): continue
    man = json.load(open(os.path.join(sess, "manifest.json"))); p = man["protocol"]
    targs = types.SimpleNamespace(pan="pan", time_col="time_s", valid_col=None, columns=None, prefix="LOG,", pan_sign=1.0, pan_offset=0.0, skip=p.get("discard_s", 0), display_lag_ms=0.0)
    for t in man["plan"]:
        fn = os.path.join(sess, t["file"])
        if not os.path.exists(fn): continue
        r = at.tracking_error(fn, targs, an.drift_fix); limp = any("LIMP" in l for l in open(fn, errors="ignore")); s3, s1 = s_metrics(fn)
        res[(i, (i - 1) // 3 + 1, f, t["path"] if "path" in t else t["file"].split("-")[1])] = (r["rms"], s3, s1, limp)
paths = ["rand1", "rand2", "sine12", "still6"]
def get(blk, f, p): return [v for (i, b, ff, pp), v in res.items() if b == blk and ff == f and pp.startswith(p[:4]) and (p in pp or True)]
print("trials:", len(res), " LIMP:", [k for k, v in res.items() if v[3]])
tab = {}
for (i, b, f, pp), v in sorted(res.items()): print(f"s{i} block{b} FILT{f} {pp:8s} E {v[0]:.3f} S3 {v[1]:.3f} S1 {v[2]:.3f}")

print("\n== paired vs shipped (FILT 0) within the same block; relative change (arm - shipped)/shipped")
def key(b, f, p): return [v for (i, bb, ff, pp), v in res.items() if bb == b and ff == f and pp == p][0]
for arm, name in ((1, "BANK"), (2, "ABGsm")):
    cnt = {m: 0 for m in "ESJ"}; n = 0; rel = {m: [] for m in "ESJ"}
    for p in ("rand1", "rand2", "sine12", "still6"):
        row = []
        for b in (1, 2, 3):
            s0, s1_ = key(b, 0, p), key(b, arm, p); d = [(s1_[0] - s0[0]) / s0[0], (s1_[1] - s0[1]) / s0[1], (s1_[2] - s0[2]) / s0[2]]; row.append(d)
            if p != "still6":
                n += 1
                for m, x in zip("ESJ", d): cnt[m] += x < 0; rel[m].append(x)
        print(f"{name:5s} {p:7s} per block (E, S3, S1) rel change: " + " | ".join(f"{d[0]:+.0%},{d[1]:+.0%},{d[2]:+.0%}" for d in row))
    allbetter = sum(1 for k in range(n) if rel["E"][k] < 0 and rel["S"][k] < 0 and rel["J"][k] < 0)
    print(f"{name}: of {n} moving-path pairs lower E in {cnt['E']}, lower S3 in {cnt['S']}, lower S1 in {cnt['J']}; all three in {allbetter}; median rel change E {np.median(rel['E']):+.1%} S3 {np.median(rel['S']):+.1%} S1 {np.median(rel['J']):+.1%}")
