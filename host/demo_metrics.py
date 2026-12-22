"""Demo-run metrics per clip from the logs (single takes, descriptive only; no statistics).
err = drift-corrected ground-truth error: bearing - (pan - pan0(t)), pan0 linearly interpolated between the mean pan read while the dot sat at 0 deg
before (re-home) and after (hold) the clip. cam = camera-measured error e*22.28 deg. lag = best-fit delay of pan(t) to bearing(t) (0..400 ms)."""
import sys, glob, os, numpy as np
sys.path.insert(0, os.path.dirname(__file__)); import demo_analyze as da
DT = 0.02
def clip(p):
    fr, sm, _ = da.load(p)
    run = [(tt, d) for t, tt, ph, d in sm if ph == "run" and tt == tt and tt >= 3.0]
    tt = np.array([x[0] for x in run]); pan = np.array([x[1]["pan"] for x in run]); th = np.array([x[1]["theta_cmd"] for x in run]); e = np.array([x[1]["e"] for x in run])
    pre = [d["pan"] for t, ttt, ph, d in sm if ph == "rehome" and ttt == ttt and ttt > -1.2]
    post = [d["pan"] for t, ttt, ph, d in sm if ph == "done" and ttt == ttt and ttt > 0.8]
    p0a, p0b = np.mean(pre), np.mean(post)
    t0, t1 = 3.0, 15.0
    pan0 = p0a + (p0b - p0a) * (tt - t0) / (t1 - t0)
    b = np.interp(tt, fr[:, 1], fr[:, 2])
    true_pan = pan - pan0
    err = b - true_pan
    dth = np.diff(th) / DT
    out = dict(rms=np.sqrt(np.mean(err ** 2)), cam=np.sqrt(np.mean((e * 22.28) ** 2)), pan_pp=np.ptp(true_pan), upd=np.sum(np.abs(np.diff(th)) > 0.05) / (tt[-1] - tt[0]),
               act=np.mean(np.abs(dth)), jerk=np.sqrt(np.mean(np.diff(dth) ** 2)) / DT / 1000.0, mean=err.mean())
    lags = np.arange(0, 21)  # ticks
    best = min(lags, key=lambda L: np.mean((b[:len(b) - L] - true_pan[L:]) ** 2))
    out["lag_ms"] = best * 20
    return out
if __name__ == "__main__":
    names = {"PI_NODB": "1 PI, DB off", "PI_DB": "2 PI + DB", "PRED_S": "3 +predictor(S)", "PRED_L": "4 +network"}
    for path in ["still4", "sine30", "rand4"]:
        print("== " + path)
        for c in names:
            o = clip(f"results/demo/film/part{list(names).index(c)+1}_take1/D01-{path}-{c}.csv")
            print(f"{names[c]:16s} rms {o['rms']:4.2f} (cam {o['cam']:4.2f}) mean {o['mean']:+5.2f}  pan p-p {o['pan_pp']:5.1f}  upd/s {o['upd']:5.1f}  cmd activity {o['act']:6.1f} deg/s  cmd jerk {o['jerk']:6.1f} kdeg/s3  lag {o['lag_ms']:3d} ms")
