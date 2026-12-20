"""M10 T4: estimate the real exposure->stamp delay L0 from rig logs. For a STILL dot, w = pan(t_cap - L0) - atan(e tan h) must be constant
for the right L0 (pan moves a lot in a PRED run). Frames are rebuilt from the 50 Hz sample rows: a new cx / frame_age drop = new frame,
capture_us = t_us - frame_age_ms.   python3 l0_fit.py LOG.csv [t_from t_to]"""
import csv, json, math, sys
import numpy as np

HFOV = 22.28


def load(path):
    S = []
    for r in csv.reader([l for l in open(path) if not l.startswith("#")][1:]):
        if len(r) >= 7 and r[6].startswith("{"):
            d = json.loads(r[6])
            if d.get("kind") == "sample":
                S.append(d)
    t = np.array([d["t_us"] * 1e-6 for d in S]); pan = np.array([d["pan"] for d in S])
    frames, last = [], None
    for d in S:
        if d["cx"] is None or not d["target_valid"]:
            continue
        cap = (d["t_us"] - d["frame_age_ms"] * 1000) * 1e-6
        if last is None or cap - last > 0.05:               # a new frame (stamps are 135 ms apart)
            frames.append((cap, d["t_us"] * 1e-6, (d["cx"] - 79.5) / 79.5, d["frame_age_ms"])); last = cap
    return t, pan, np.array(frames), S


def w_series(t, pan, frames, L0, b=0.0):
    ang = np.degrees(np.arctan(frames[:, 2] * math.tan(math.radians(HFOV))))
    return np.interp(frames[:, 0] - L0, t, pan) - ang + b


if __name__ == "__main__":
    t, pan, fr, S = load(sys.argv[1])
    lo, hi = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (t[0], t[-1])
    m = (fr[:, 0] > lo) & (fr[:, 0] < hi); fr = fr[m]
    print("frames", len(fr), "age at arrival mean %.0f ms (min %.0f max %.0f)" % (fr[:, 3].mean(), fr[:, 3].min(), fr[:, 3].max()),
          "| pan range %.1f..%.1f" % (np.interp(fr[:, 0], t, pan).min(), np.interp(fr[:, 0], t, pan).max()))
    for L0 in np.arange(0.0, 0.241, 0.02):
        w = w_series(t, pan, fr, L0)
        print("L0 %3.0f ms  std(w) %.2f deg" % (L0 * 1e3, w.std()))
