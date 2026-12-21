"""G4 causal test: streak length vs the exposure register. Primary statistic = the pre-registered L (position baseline from still_pos, auto exposure); secondary L_xy = sqrt(12*max(0, sx2-sy2-(bx-by)(cx))). Uses frozen px/deg, tau from results/M14/gate1/frozen_from_run1.json. Also validates the statistic on auto_run2."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import m14_gate1_analyze as A

fz = json.load(open(os.path.join(HERE, "..", "results", "M14", "gate1", "frozen_from_run1.json")))
pxd, tau, Tfz = fz["px_per_deg"], fz["tau_s"], fz["T_eff_s"]


def session(d):
    raw, hdr, fl, meta = A.load(d)
    c, Aw = meta["args"]["center"], meta["args"]["span"]
    t_us = hdr[:, 2] / 1e6
    b, a0 = np.polyfit(t_us, hdr[:, 0], 1); res = hdr[:, 0] - (a0 + b * t_us); k = res <= np.quantile(res, 0.5)
    b, a0 = np.polyfit(t_us[k], hdr[k, 0], 1); tc = a0 + b * t_us
    out = {}
    for bl in meta["blocks"]:
        for i in range(len(raw)):
            t = tc[i] - tau
            if bl["t_start"] + 0.5 < t - 0.1 and t + 0.1 < bl["t_end"]:
                tt = np.array([t - 0.06, t, t + 0.06]); th, vv = A.theta_vec(tt - bl["t_start"], bl["speed"], c, Aw)
                if not np.all(vv == vv[0]):
                    continue
                f = A.blob_feats(raw[i].tobytes())
                if f["valid"]:
                    out.setdefault(bl["speed"], []).append((np.sqrt(12 * max(0, f["sx2"] - np.polyval(fz["base"]["bx"], f["cx"]))), f["peak"], hdr[i, 3], hdr[i, 4], np.sqrt(12 * max(0, f["sx2"] - f["sy2"] - (np.polyval(fz["base"]["bx"], f["cx"]) - np.polyval(fz["base"]["by"], f["cx"]))))))
    return out


# validation on the auto run (exposure register 12544): statistic vs the baseline-based one
o = session(os.path.join(HERE, "..", "results", "M14", "gate1", "auto_run2"))
print("validation auto_run2 baseline-free L (px) per speed:", {int(s): round(float(np.mean([x[0] for x in v])), 2) for s, v in sorted(o.items())})
print("                 expected v*T (T=%.1f ms):" % (Tfz * 1e3), {int(s): round(s * pxd * Tfz, 2) for s in sorted(o)})
rows = []
for E in (3136, 6272, 9408, 12544):
    o = session(os.path.join(HERE, "..", "results", "M14", "gate1", f"man_{E}"))
    L60 = np.array([x[0] for x in o.get(60.0, [])]); L0 = np.array([x[0] for x in o.get(0.0, [])])
    reg = int(np.median([x[2] for x in o[60.0]])); gain = int(np.median([x[3] for x in o[60.0]])); pk = float(np.mean([x[1] for x in o[60.0]]))
    Lxy60 = np.mean([x[4] for x in o[60.0]]); rows.append((E, reg, gain, pk, L0.mean(), L60.mean(), L60.std(), len(L60), Lxy60))
    print(f"man exp={E} reg={reg} ({reg / 16:.0f} lines) gain={gain} peak={pk:.0f}  L(0)={L0.mean():.2f} L(60)={L60.mean():.2f}+-{L60.std():.2f} px n={len(L60)}  implied T={L60.mean() / (60 * pxd) * 1e3:.1f} ms  L_xy(60)={Lxy60:.2f}")
x = np.array([r[1] for r in rows], float) / 16.0; y = np.array([r[5] for r in rows])
p = np.polyfit(x, y, 1); r2 = 1 - ((y - np.polyval(p, x)) ** 2).sum() / ((y - y.mean()) ** 2).sum()
r2o = 1 - ((y - x * (y * x).sum() / (x * x).sum()) ** 2).sum() / ((y - y.mean()) ** 2).sum()
slope0 = (y * x).sum() / (x * x).sum()
print(f"G4 L(60) vs exposure lines: linear fit R2={r2:.3f} (through origin R2={r2o:.3f}); slope through origin {slope0:.4f} px/line -> {slope0 / (60 * pxd) * 1e3:.4f} ms per line  => line time (T/784 lines) = {Tfz * 1e3 / 784:.4f} ms  G4 pass (R2>=0.9): {r2 >= 0.9}")
json.dump(dict(rows=rows, r2=r2, r2_origin=r2o, slope_px_per_line=slope0, g4=bool(r2 >= 0.9)), open(os.path.join(HERE, "..", "results", "M14", "gate1", "g4_summary.json"), "w"), indent=1, default=float)
