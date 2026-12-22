"""AUDIT gate 11 geometry estimate (docs/AUDIT/R8_PREREG.md). Still dots were shown at bearings b_i assuming D0 = 250 mm, i.e. at screen offsets x_i = D0 tan(b_i). The closed loop
(PI+PRED, FILT 0) settles the turntable at the angle the camera sees the dot at; at the true distance D that angle is theta_i = atan(x_i / D). Fit tan(theta_i) = k tan(b_i) + c over the
trials (c = per-boot IMU zero offset); D = D0 / k. Uses only the IMU pan (never the controller input). Usage: .venv/bin/python results/AUDIT/rig_g11_geom.py <run_dir> [D0] [duration_s]
Writes <run_dir>/geometry.json. Exits 1 (STOP) if the relative SE of D > 10 % or any trial has < 90 % valid frames."""
import csv, glob, json, math, os, re, sys
import numpy as np
run = sys.argv[1]; D0 = float(sys.argv[2]) if len(sys.argv) > 2 else 250.0; DUR = float(sys.argv[3]) if len(sys.argv) > 3 else 12.0   # trial duration; the fit window is the last 3 s of the TRIAL (not the rehome tail)
b, th, val = [], [], []
for f in sorted(glob.glob(os.path.join(run, "B*-geo*-PRED.csv"))):
    mm_ = re.search(r"geo([mp])(\d+)-PRED", os.path.basename(f)); bb = float(mm_.group(2)) * (-1 if mm_.group(1) == "m" else 1); pan = []; v = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[6].startswith('{"kind": "sample"'):
            try: d = json.loads(r[6])
            except Exception: continue
            if not (DUR - 3.0 <= float(r[1]) < DUR): continue
            pan.append(d["pan"]); v.append(1.0 if d["target_valid"] else 0.0)
    if len(pan) < 100: continue   # 3 s at 50 Hz = 150 samples
    b.append(bb); th.append(np.mean(pan)); val.append(np.mean(v) * 100)   # last ~5 s of the trial
b, th, val = np.array(b), np.array(th), np.array(val)
x = np.tan(np.radians(b)); y = np.tan(np.radians(th)); A = np.c_[x, np.ones_like(x)]
(k, c), *_ = np.linalg.lstsq(A, y, rcond=None); res = y - A @ np.array([k, c]); dof = max(len(x) - 2, 1)
se_k = math.sqrt(np.sum(res ** 2) / dof / np.sum((x - x.mean()) ** 2)); D = D0 / k; se_D = D * se_k / k; se_c = math.sqrt(np.sum(res ** 2) / dof / len(x)); c_deg = math.degrees(math.atan(c)); se_c_deg = math.degrees(se_c)   # c: per-boot IMU zero + any sideways offset of the screen (not separable); baseline at D=250 in gate 10's sweep: 0.04 deg
out = dict(D0=D0, n=len(b), bearings=b.tolist(), pan_mean=th.tolist(), valid_pct=val.tolist(), k=float(k), c=float(c), D_est_mm=float(D), D_se_mm=float(se_D), rel_se=float(se_D / D), min_valid=float(val.min()), c_deg=c_deg, c_se_deg=se_c_deg)
json.dump(out, open(os.path.join(run, "geometry.json"), "w"), indent=1)
print(f"offset c = {c_deg:+.2f} +- {se_c_deg:.2f} deg; n={len(b)} k={k:.3f} D_est={D:.0f} mm (SE {se_D:.0f}, {100 * se_D / D:.1f} %), min valid {val.min():.0f} %, pan per bearing: " + ", ".join(f"{p:+.0f}->{q:+.2f}" for p, q in zip(b, th)))
bad = []
if len(b) < 6: bad.append(f"only {len(b)}/6 trials")
if se_D / D > 0.10: bad.append("relative SE of D > 10 %")
if val.min() < 90: bad.append("a trial under 90 % valid frames")
if abs(c_deg) > 1.5: bad.append(f"intercept (sideways offset + IMU zero) {c_deg:+.2f} deg exceeds 1.5 deg")
if not (150 <= D <= 400): bad.append(f"D_est {D:.0f} outside the allowed 150-400 mm (screen coverage / pre-flight range)")
print("STOP: " + "; ".join(bad) if bad else "geometry OK"); sys.exit(1 if bad else 0)
