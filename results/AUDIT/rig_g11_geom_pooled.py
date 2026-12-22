"""AUDIT gate 11 pooled geometry (R8 Amendment 2): fits the two 6-dot runs jointly, tan(pan) = k tan(b) + c_run (one intercept per boot = per-boot IMU zero + sideways offset), D = D0/k.
Also checks the two separate estimates agree: z = |D1 - D2| / sqrt(se1^2 + se2^2) must be <= 2, else STOP (no averaging over a disagreement).
Usage: .venv/bin/python results/AUDIT/rig_g11_geom_pooled.py results/AUDIT/rig_g11_geom results/AUDIT/rig_g11_geom2 [D0] [duration]; writes results/AUDIT/rig_g11_geometry_pooled.json"""
import csv, glob, json, math, os, re, sys
import numpy as np
dirs = sys.argv[1:3]; D0 = float(sys.argv[3]) if len(sys.argv) > 3 else 250.0; DUR = float(sys.argv[4]) if len(sys.argv) > 4 else 12.0
rows = []
for ri, run in enumerate(dirs):
    for f in sorted(glob.glob(os.path.join(run, "B*-geo*-PRED.csv"))):
        m = re.search(r"geo([mp])(\d+)-PRED", os.path.basename(f)); bb = float(m.group(2)) * (-1 if m.group(1) == "m" else 1); pan = []; v = []
        for r in csv.reader(open(f)):
            if len(r) > 6 and r[6].startswith('{"kind": "sample"'):
                try: d = json.loads(r[6])
                except Exception: continue
                if DUR - 3.0 <= float(r[1]) < DUR: pan.append(d["pan"]); v.append(1.0 if d["target_valid"] else 0.0)
        if len(pan) >= 100: rows.append((ri, bb, float(np.mean(pan)), 100 * float(np.mean(v))))
R = np.array(rows); run_i = R[:, 0].astype(int); x = np.tan(np.radians(R[:, 1])); y = np.tan(np.radians(R[:, 2]))
def fit(sel, nrun):
    X = np.c_[x[sel], np.array([[1.0 if r == j else 0.0 for j in range(nrun)] for r in run_i[sel]])] if nrun > 1 else np.c_[x[sel], np.ones(sel.sum())]
    beta, *_ = np.linalg.lstsq(X, y[sel], rcond=None); res = y[sel] - X @ beta; dof = max(len(res) - X.shape[1], 1)
    cov = np.sum(res ** 2) / dof * np.linalg.inv(X.T @ X); k = beta[0]; D = D0 / k; se = D * math.sqrt(cov[0, 0]) / k
    return D, se, beta, math.sqrt(np.sum(res ** 2) / dof)
D1, s1, b1, _ = fit(run_i == 0, 1); D2, s2, b2, _ = fit(run_i == 1, 1); Dp, sp, bp, rs = fit(np.ones(len(R), bool), 2)
z = abs(D1 - D2) / math.sqrt(s1 ** 2 + s2 ** 2)
out = dict(D0=D0, runs=dirs, D1=D1, se1=s1, D2=D2, se2=s2, z=z, D_est_mm=Dp, D_se_mm=sp, rel_se=sp / Dp, c_deg=[math.degrees(math.atan(c)) for c in bp[1:]], resid_rms_tan=rs, min_valid=float(R[:, 3].min()), n=len(R))
json.dump(out, open("results/AUDIT/rig_g11_geometry_pooled.json", "w"), indent=1)
print(f"run1 D={D1:.0f} (SE {s1:.0f}); run2 D={D2:.0f} (SE {s2:.0f}); z={z:.2f}; POOLED D={Dp:.0f} mm (SE {sp:.0f}, {100 * sp / Dp:.1f} %), c per boot {[round(c, 2) for c in out['c_deg']]} deg, min valid {out['min_valid']:.0f} %, n={len(R)}")
bad = []
if len(R) < 12: bad.append(f"only {len(R)}/12 trials")
if z > 2: bad.append(f"the two distance estimates disagree (z = {z:.1f} > 2)")
if R[:, 3].min() < 90: bad.append("a geometry trial under 90 % valid")
if not (150 <= Dp <= 400): bad.append(f"pooled D {Dp:.0f} outside 150-400 mm")
if max(abs(c) for c in out["c_deg"]) > 1.5: bad.append("an intercept exceeds 1.5 deg")
print("STOP: " + "; ".join(bad) if bad else "pooled geometry OK"); sys.exit(1 if bad else 0)
