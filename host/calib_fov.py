#!/usr/bin/env python3
"""Camera focal length and lens->glass distance from a servo sweep (firmware CAM_SWEEP), no ruler.
  python3 host/calib_fov.py sweep.log [--dot-mm 30]
At each stop the log has  SWEEP_POS,<pulse_us>,<yaw_deg>  then a frame dump. The dot's pixel x is f*tan(b0 + s*yaw)+c,
so a fit over the stops gives the focal length f in pixels (and half FOV); distance z = f * dot_mm / dot_px."""
import argparse, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from frame_to_png import read_frame

def dot_stats(pixels):
    h, w = len(pixels), len(pixels[0])
    lum = np.array([[0.3 * r + 0.59 * g + 0.11 * b for (r, g, b) in row] for row in pixels])
    m = lum > 215
    ys, xs = np.nonzero(m)
    if len(xs) < 80: return None
    # biggest blob only: keep pixels within 3 sigma of the median
    mx, my = np.median(xs), np.median(ys)
    k = (abs(xs - mx) < 20) & (abs(ys - my) < 20)
    xs, ys = xs[k], ys[k]
    return dict(cx=xs.mean(), cy=ys.mean(), w=4 * xs.std(), h=4 * ys.std(), n=len(xs))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("log"); ap.add_argument("--dot-mm", type=float, default=30.0)
    a = ap.parse_args()
    txt = open(a.log, errors="replace").read()
    blocks = txt.split("SWEEP_POS,")[1:]
    rows = []
    for b in blocks:
        head, _, rest = b.partition("\n")
        pulse, yaw = head.strip().split(",")[:2]
        end = rest.find("SWEEP_DONE_POS")
        open("/tmp/_fov_block.txt", "w").write(rest[:end] if end > 0 else rest)
        try:
            w, h, valid, cx, cy, px, mask = read_frame("/tmp/_fov_block.txt")
        except SystemExit as e:
            print("frame skipped:", e); continue
        d = dot_stats(px)
        if d and d['w'] > 18 and 12 < d['cx'] < 148: rows.append((int(pulse), float(yaw), d))   # drop stops where the dot is cut by the frame edge
    if len(rows) < 4: sys.exit(f"need >= 4 usable positions, got {len(rows)}")
    print("pulse  yaw   dot_x  dot_y  w_px  h_px")
    for p, y, d in rows: print(f"{p}  {y:6.2f}  {d['cx']:6.1f} {d['cy']:6.1f} {d['w']:5.1f} {d['h']:5.1f}")
    yaw = np.array([r[1] for r in rows]); x = np.array([r[2]["cx"] for r in rows])
    best = None
    for s in (+1, -1):
        for f in np.arange(100, 400, 1.0):
            # x = c0 + f*tan(b0 + s*yaw): fit b0 and c0 by grid on b0, LS on c0
            for b0 in np.radians(np.arange(-30, 30.1, 0.25)):
                pred = f * np.tan(b0 + s * np.radians(yaw))
                c0 = float(np.clip(np.mean(x - pred), 76.5, 82.5)); err = np.sum((x - pred - c0) ** 2)   # principal point near the image centre
                if best is None or err < best[0]: best = (err, s, f, math.degrees(b0), c0)
    err, s, f, b0, c0 = best
    rms = math.sqrt(err / len(x))
    wmean = np.mean([r[2]["w"] for r in rows])
    z = f * a.dot_mm / wmean
    print(f"\nfit: sign {s:+d}, f = {f:.0f} px (half FOV {math.degrees(math.atan(80 / f)):.1f} deg), fit rms {rms:.2f} px")
    print(f"dot width {wmean:.1f} px -> lens-to-glass distance z = {z:.0f} mm")

if __name__ == "__main__":
    main()
