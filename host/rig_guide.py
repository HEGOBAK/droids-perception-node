#!/usr/bin/env python3
"""Turn one camera frame of the red screen dot into "move / tilt" instructions.

  python3 host/rig_guide.py <log with FRAME_BEGIN..FRAME_END dump> [--dot-mm 30] [--hfov 26.3] [--target-d 240]

What it measures (all from the red mask the board dumps, see host/frame_to_png.py):
  distance  z = dot_mm * f_px / d_px          f_px = (W/2) / tan(half FOV), d_px = 4 * sigma_x of the blob
  lean      acos(d_y / d_x)                   a round dot on a screen leaning back by L is squashed by cos(L)
  pitch     atan((H/2 - cy) / f_px)           how far above the lens axis the dot sits (+ = above)
  lateral   (cx - W/2) / f_px * z             sideways offset of the dot from the lens axis, mm
Limits: z is lens->dot along the camera axis (≈ D, shaft->glass, within a few mm); the lean needs a
blob >= ~15 px wide or it is flagged low confidence; lean cannot be signed (back vs forward), the screen
only leans back in practice.
"""
import argparse, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LEAN_OK = (8.0, 17.0)      # deg back from vertical = lid about 98-107 deg open
PITCH_OK = (0.0, 6.0)      # M6 C3: dot 2-5 deg above the lens is fine


def measure(mask, dot_mm, hfov_deg):
    h, w = len(mask), len(mask[0])
    pts = [(x, y) for y in range(h) for x in range(w) if mask[y][x]]
    n = len(pts)
    if n < 20:
        return None
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sx = math.sqrt(sum((p[0] - mx) ** 2 for p in pts) / n)
    sy = math.sqrt(sum((p[1] - my) ** 2 for p in pts) / n)
    dx, dy = 4 * sx, 4 * sy                       # filled disc: sigma = diameter / 4
    f_px = (w / 2) / math.tan(math.radians(hfov_deg))
    z = dot_mm * f_px / dx
    ratio = min(1.0, dy / dx)
    lean = math.degrees(math.acos(ratio))
    pitch = math.degrees(math.atan(((h / 2 - 0.5) - my) / f_px))
    lateral = (mx - (w / 2 - 0.5)) / f_px * z
    return dict(n=n, cx=mx, cy=my, dx=dx, dy=dy, z=z, lean=lean, pitch=pitch, lateral=lateral,
                low_conf=dx < 15)


def advice(m, target_d, tol_d=10.0):
    out = []
    dd = m["z"] - target_d
    if abs(dd) <= tol_d:
        out.append(f"DISTANCE OK: {m['z']:.0f} mm (target {target_d:.0f} ± {tol_d:.0f}).")
    elif dd > 0:
        out.append(f"DISTANCE: {m['z']:.0f} mm, too far. Slide the laptop {dd:.0f} mm TOWARD the rig (further under the turntable).")
    else:
        out.append(f"DISTANCE: {m['z']:.0f} mm, too close. Pull the laptop {-dd:.0f} mm AWAY from the rig.")
    lo, hi = LEAN_OK
    if m["lean"] > hi:
        out.append(f"TILT: screen leans back ~{m['lean']:.0f}°. Close the lid ~{m['lean'] - (lo + hi) / 2:.0f}° (aim for 100–105° open). Re-measure D afterwards.")
    elif m["lean"] < lo:
        out.append(f"TILT: screen leans back only ~{m['lean']:.0f}°. Open the lid ~{(lo + hi) / 2 - m['lean']:.0f}° more (aim for 100–105° open).")
    else:
        out.append(f"TILT OK: ~{m['lean']:.0f}° back from vertical.")
    if m["low_conf"]:
        out.append("  (tilt estimate low confidence: dot is only %.0f px wide; use a bigger dot or move closer)" % m["dx"])
    p0, p1 = PITCH_OK
    if m["pitch"] > p1:
        out.append(f"HEIGHT: dot is {m['pitch']:.1f}° above the lens. Press ↓ in the setup screen until it is within 0–{p1:.0f}°.")
    elif m["pitch"] < p0:
        out.append(f"HEIGHT: dot is {-m['pitch']:.1f}° below the lens. Press ↑ in the setup screen.")
    else:
        out.append(f"HEIGHT OK: {m['pitch']:.1f}° above the lens.")
    if abs(m["lateral"]) > 8:
        side = "right" if m["lateral"] > 0 else "left"
        out.append(f"SIDEWAYS: dot is {abs(m['lateral']):.0f} mm {side} of the lens axis (servo at 1500 µs). Shift the laptop {abs(m['lateral']):.0f} mm {'right' if m['lateral'] < 0 else 'left'}, or adjust TRIM_US.")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--dot-mm", type=float, default=30.0)
    ap.add_argument("--hfov", type=float, default=26.3, help="half FOV in deg (M8 measures it)")
    ap.add_argument("--target-d", type=float, default=240.0)
    a = ap.parse_args()
    from frame_to_png import read_frame
    w, h, valid, cx, cy, _px, mask = read_frame(a.log)
    m = measure(mask, a.dot_mm, a.hfov)
    if m is None:
        sys.exit("no red dot found in the frame (fewer than 20 red pixels): is the dot on screen, in view, at full brightness?")
    print(f"blob {m['n']} px, width {m['dx']:.1f} px, height {m['dy']:.1f} px, centre ({m['cx']:.1f},{m['cy']:.1f})")
    print("\n".join(advice(m, a.target_d)))


if __name__ == "__main__":
    main()
