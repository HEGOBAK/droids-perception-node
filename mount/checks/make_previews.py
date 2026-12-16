#!/usr/bin/env python3
"""Renders the preview PNGs in mount/previews and labels them with PIL.

3D views: OpenSCAD (via xvfb-run). Callouts: for each label the same view is rendered again with a small
magenta marker sphere at the labelled point (MARK=...), the marker is found in that image and the callout
arrow is drawn to it on the clean render. Camera-view diagram: matplotlib.
Run from anywhere: python3 checks/make_previews.py
"""
import math, os, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SCAD = os.path.join(ROOT, "droids_rig.scad")
OUT = os.path.join(ROOT, "previews")
TMP = tempfile.mkdtemp(prefix="rigprev_")
os.makedirs(OUT, exist_ok=True)
W = 1600
BG = (247, 248, 248)
FB = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SIZE = (2400, 1800)

# key numbers (keep in sync with droids_rig.scad; echoed there as "RIG ...")
TT_TOP, CAM_Z, LENS_Y, ESP_TOP = 35.2, 50.2, 1.1, 91.7
MAST_P = (-63, 0)
SRX = 38.25   # SR04P centre x

def scad_png(tag, defs, eye, center, proj="p", viewall=False):
    out = os.path.join(TMP, tag + ".png")
    cam = ",".join(str(v) for v in list(eye) + list(center))
    cmd = ["xvfb-run", "-a", "openscad", "-q", "-o", out, f"--imgsize={SIZE[0]},{SIZE[1]}", "--colorscheme=Tomorrow",
           f"--projection={proj}", f"--camera={cam}"] + (["--viewall"] if viewall else [])
    for k, v in defs.items(): cmd += ["-D", f"{k}={v}"]
    subprocess.run(cmd + [SCAD], check=True)
    return Image.open(out).convert("RGB")

def find_marker(im):
    a = np.asarray(im).astype(int)
    m = (a[:, :, 0] - a[:, :, 1] > 70) & (a[:, :, 2] - a[:, :, 1] > 70) & (abs(a[:, :, 0] - a[:, :, 2]) < 80)
    if m.sum() < 4: return None
    ys, xs = np.nonzero(m)
    return float(xs.mean()), float(ys.mean())

def rot(p, ang):
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2])

def view(name, title, sub, defs, eye, center, proj="p", viewall=False, labels=(), max_h=1250):
    """labels: (text, world_point, (dx, dy) label offset in output px)"""
    jobs = [(name, defs)] + [(f"{name}_m{i}", {**defs, "MARK": "[%.2f,%.2f,%.2f]" % tuple(p)}) for i, (_, p, _) in enumerate(labels)]
    with ThreadPoolExecutor(4) as ex:
        ims = list(ex.map(lambda j: scad_png(j[0], j[1], eye, center, proj, viewall), jobs))
    base = ims[0]
    anchors = [find_marker(m) for m in ims[1:]]
    # crop to content
    bg = Image.new("RGB", base.size, base.getpixel((2, 2)))
    box = ImageChops.difference(base, bg).convert("L").point(lambda p: 255 if p > 12 else 0).getbbox()
    pad = 60
    box = (max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, base.width), min(box[3] + pad, base.height))
    im = base.crop(box)
    s = min((W - 80) / im.width, max_h / im.height)
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    top = 125
    can = Image.new("RGB", (W, im.height + top + 30), BG)
    ox = (W - im.width) // 2
    can.paste(im, (ox, top))
    d = ImageDraw.Draw(can)
    d.text((40, 26), title, fill=(25, 25, 25), font=ImageFont.truetype(FB, 44))
    d.text((40, 80), sub, fill=(90, 90, 90), font=ImageFont.truetype(FR, 25))
    f = ImageFont.truetype(FB, 25)
    for (text, _, (dx, dy)), a in zip(labels, anchors):
        if a is None:
            print(f"  (label '{text}' hidden in {name}, skipped)"); continue
        ax, ay = ox + (a[0] - box[0]) * s, top + (a[1] - box[1]) * s
        lx, ly = ax + dx, ay + dy
        tw = d.textlength(text, font=f)
        lx = min(max(lx, 10), W - tw - 20)
        cx, cy = (lx + tw / 2, ly + 13)
        # line from the box edge to the anchor
        d.line([(cx, cy), (ax, ay)], fill=(200, 30, 30), width=3)
        d.ellipse([ax - 6, ay - 6, ax + 6, ay + 6], fill=(200, 30, 30))
        d.rounded_rectangle([lx - 10, ly - 6, lx + tw + 10, ly + 33], 8, fill=(255, 255, 255), outline=(200, 30, 30), width=2)
        d.text((lx, ly - 1), text, fill=(30, 30, 30), font=f)
    p = os.path.join(OUT, name + ".png"); can.save(p, optimize=True); print("wrote", p, can.size)

A = {"PART": '"assembly"'}
lens = (0, LENS_Y, CAM_Z)
# 1 hero, pan +20
a = 20
view("01_hero_iso", "Droids rig - assembly (pan +20 deg)",
     "SG90 upright in the base, 80 mm turntable on its horn, ESP32 USB-up, IMU chip-down, USB cable from the mast, SR04P = phase 2",
     {**A, "ANGLE": a}, (430, 390, 330), (-5, -30, 60),
     labels=[("camera (faces +y)", rot(lens, a), (60, -40)),
             ("ESP32 (USB up)", rot((-7, -6, 80), a), (-330, -60)),
             ("USB-C cable", (0, 3, 140), (-280, -20)),
             ("cable mast", (MAST_P[0] + 8, MAST_P[1] + 6, 120), (60, 0)),
             ("turntable (80 mm)", rot((28.6, 28.6, 31), a), (60, 60)),
             ("rubber-band post", rot((20.5, -1, TT_TOP + 9.8), a), (-420, 40)),
             ("pan scale (rear)", (40, -40, 3.6), (60, 40)),
             ("breadboard bay", (35, -100, 12.5), (-380, 30)),
             ("SR04P (phase 2)", rot((SRX, 0.5, 74), a), (-420, -120))])
# 2 front (orthographic)
view("02_front", "Front (the view from the screen)",
     "camera centre 50.2 mm above the table, on the pan axis; lens front 1.1 mm in front of it; the base ends 12 mm in front of the axis",
     A, (0, 500, 85), (0, 0, 85), "o", True,
     labels=[("camera lens", lens, (-330, -40)),
             ("USB-C plug + cable on the axis", (0, -5, 110), (-460, -30)),
             ("cable mast", (MAST_P[0], MAST_P[1] + 9, 120), (40, 0)),
             ("rubber-band posts", (-20.5, -2.5, TT_TOP + 9.8), (40, 60)),
             ("SG90 pocket", (-5, 10.1, 12), (-300, 40)),
             ("SR04P (phase 2)", (SRX, 0.5, 74), (-60, -200))])
# 3 side
view("03_side", "Side (from +x), laptop pushed against the base",
     "the keyboard deck slides under the turntable; the cable drops off the mast nose 85 mm above the board top",
     {**A, "PHASE2": "false", "LAPTOP": "true"}, (500, 0, 85), (0, 0, 85), "o", True,
     labels=[("camera", lens, (80, -20)), ("laptop deck under the turntable", (150, 60, 15), (40, -90)),
             ("header pins + jumper housings (back)", (14.5, -18, 60), (-560, -40)),
             ("IMU, chip down, pins up", (10.8, -30.4, TT_TOP + 3.5), (-470, 60)),
             ("turntable on the horn", (40.5, 0, 31), (80, 50)),
             ("SG90 in drop-in pocket", (11.9, 0, 12), (80, 30)),
             ])
# 4 top with the scale (pan +30)
a = 30
view("04_top_scale", "Top - reading the pan angle",
     "rear pointer vs the fixed rear scale (ticks 5 deg, labels 15). Shown at +30 = camera L (CCW): the rear pointer moves RIGHT. Read looking straight down.",
     {**A, "ANGLE": a}, (0, -25, 500), (0, -25, 0), "o", True,
     labels=[("pointer (turntable, rear)", rot((0, -42, TT_TOP), a), (60, 40)),
             ("0 deg arrow", (0, -55.5, 3.6), (-280, 30)),
             ("IMU", rot((0, -24, TT_TOP + 18), a), (60, 60)),
             ("ESP32 spine", rot((6.2, -13, TT_TOP + 26.5), a), (90, -40)),
             ("breadboard bay (83 x 55)", (0, -91.5, 12.5), (-150, 0)),
             ("mast socket", (MAST_P[0] - 2, MAST_P[1] - 9, 23), (-120, 60))])
# 5 exploded
view("05_exploded", "Exploded - assembly order (bottom to top)",
     "base -> SG90 (2 screws beside the tabs) -> horn in the fan recess -> turntable+horn on the spline, set 0, glue -> ESP32 + band, IMU -> mast; SR04 later",
     {"PART": '"exploded"'}, (380, 420, 360), (-10, -30, 90),
     labels=[("1 base", (40, 40, 3.6), (40, 40)),
             ("2 SG90 drops in (slots at both ends)", (-5, 6.2, 37), (-560, 40)),
             ("3 horn", (14, 0, 34.8 + 50), (-260, -10)),
             ("4 turntable", (28.6, 28.6, 31 + 75), (60, 50)),
             ("5 ESP32 + IMU", (-14, -8, 160 + 30), (-380, -40)),
             ("6 cable mast", (MAST_P[0] - 52, MAST_P[1] - 42, 120), (-320, 0)),
             ("phase 2: SR04P + bracket", (SRX + 30, 0.5, 74 + 115), (40, -60))])
# 6 parts alone, print orientation
parts = [("base", "part_01_base", "01_base - print flat as shown (about 1.4 h)", (180, -260, 220), (0, -40, 5)),
         ("turntable", "part_02_turntable", "02_turntable - print as shown (horn recess opens UP)", (140, 160, 160), (0, -5, 8)),
         ("cable_mast", "part_03_cable_mast", "03_cable_mast - prints flat; the V-groove takes the USB cable", (60, 40, 300), (33, 80, 0)),
         ("sr04_bracket", "part_04_sr04_bracket", "04_sr04_bracket - phase 2, prints standing as shown", (110, 90, 90), (36, -12, 15)),
         ("fit_test", "part_00_fit_test", "00_fit_test - servo pocket, horn recess, ESP32 holder, IMU pocket", (90, -150, 160), (28, 18, 3))]
for part, fn, title, eye, c in parts:
    view(fn, title, f"stl/{fn[5:]}.stl   (same part in stl/fit-tighter and stl/fit-looser)", {"PART": f'"{part}"'}, eye, c, "p", True)

# 7 camera view direction vs the screen target, with the laptop drawn (matplotlib)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
BASE_FRONT, DECK_D, DECK_H = 12.0, 215.0, 15.0     # 13" MacBook deck depth (14" MBP: 221)
TILT = 20.0                                         # screen leaned back 20 deg from vertical (110 deg opening)
y_h, z_h = BASE_FRONT + 0.5 + DECK_D - 5, 10.0      # hinge line (assumed)
D = y_h + (CAM_Z - z_h) * math.tan(math.radians(TILT)) - (LENS_Y - 1.6)   # lens optical centre ~1.6 behind its front
hfov, vfov = 54.0, 41.0        # OV2640 stock ~66 deg diagonal lens, 4:3 (assumed)
scr_w, dot_r = 286.0, 15.0     # 13.3" active width; 30 mm dot
reach = math.degrees(math.atan((scr_w / 2 - dot_r) / D))
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7.6), dpi=100, gridspec_kw={"width_ratios": [1.15, 1]})
for ax in (ax1, ax2): ax.set_aspect("equal"); ax.grid(alpha=0.25)
# top view
ax1.add_patch(plt.Rectangle((-150, BASE_FRONT + 0.5), 300, DECK_D, fc="#c9ced4", ec="#888", alpha=0.6, label="laptop deck (13 in, 215 deep)"))
ax1.add_patch(plt.Rectangle((-73, -125), 146, 125 + BASE_FRONT, fc="#d9d4c7", ec="#999", alpha=0.8, label="base (front edge y = +12)"))
ax1.add_patch(plt.Circle((0, 0), 40, fc="#e9e4d8", ec="#777", alpha=0.9))
ax1.plot([-14.1, 14.1], [-8.4, -8.4], color="#1d1d1f", lw=5)
ax1.plot(0, LENS_Y, "o", color="#7a5cff", ms=8)
for ang, col, ls, lab in [(0, "#7a5cff", "-", "camera FOV at pan 0 (~54 deg, assumed)"), (reach, "#2a9d8f", "--", f"FOV at pan +{reach:.0f} (dot at the screen edge)")]:
    for e in (-hfov / 2, hfov / 2):
        t = math.radians(90 + ang + e); ax1.plot([0, 320 * math.cos(t)], [LENS_Y, LENS_Y + 320 * math.sin(t)], ls, color=col, lw=1.4, label=lab if e > 0 else None)
ax1.plot([-scr_w / 2, scr_w / 2], [D, D], color="#222", lw=6, label="screen at dot height (13.3 in, 286 wide)")
for b in (-reach, -15, 15, reach):
    x = D * math.tan(math.radians(-b)); ax1.add_patch(plt.Circle((x, D), dot_r, fc="#e63946", alpha=0.35))
    ax1.annotate(f"{b:+.0f}", (x, D + 20), ha="center", fontsize=10, color="#e63946")
ax1.add_patch(plt.Circle((0, D), dot_r, fc="#e63946", label="30 mm red dot"))
ax1.set_title(f"Top: D = {D:.0f} mm (13 in; 14 in ~{D + 6:.0f}) -> 30 mm dot reachable to +-{reach:.0f} deg\n(+ bearing / + pan = L = CCW from above = -x)", fontsize=12)
ax1.set_xlim(-200, 200); ax1.set_ylim(-130, 290); ax1.set_xlabel("x (mm)"); ax1.set_ylabel("y (mm)")
ax1.legend(loc="lower left", fontsize=8.5)
# side view
ax2.add_patch(plt.Rectangle((BASE_FRONT + 0.5, 0), DECK_D, DECK_H, fc="#c9ced4", ec="#888"))
t = math.radians(TILT)
ax2.plot([y_h, y_h + 215 * math.sin(t)], [z_h, z_h + 215 * math.cos(t)], color="#222", lw=6)
ax2.add_patch(plt.Rectangle((-40, 28.1), 80, 7.1, fc="#e9e4d8", ec="#999"))
ax2.add_patch(plt.Rectangle((-9.2, TT_TOP), 1.6, 56.5, fc="#1d1d1f"))
ax2.add_patch(plt.Rectangle((-125, 0), 125 + BASE_FRONT, 3, fc="#d9d4c7"))
ax2.add_patch(plt.Rectangle((-17, 3), 33, 16.3, fc="#d9d4c7", ec="#999"))
ax2.plot(LENS_Y, CAM_Z, "o", color="#7a5cff", ms=8)
for e in (-vfov / 2, vfov / 2):
    tt = math.radians(e); ax2.plot([LENS_Y, 290], [CAM_Z, CAM_Z + (290 - LENS_Y) * math.tan(tt)], "-", color="#7a5cff", lw=1.4)
ax2.plot(D, CAM_Z, "o", color="#e63946", ms=11)
ax2.annotate(f"red dot centre at camera height\n({CAM_Z:.0f} mm); may sit 10-20 mm higher\n(only adds 2-5 deg pitch)", (D, CAM_Z), xytext=(D - 230, CAM_Z + 120), fontsize=10,
             arrowprops=dict(arrowstyle="->", color="#e63946"))
ax2.annotate("deck slides under the\nturntable (underside z 28)", (40, 15), xytext=(60, -45), fontsize=10, arrowprops=dict(arrowstyle="->", color="#555"))
ax2.axhline(0, color="#777", lw=1)
ax2.set_title(f"Side: optical axis horizontal at z = {CAM_Z:.1f} mm\n(screen 20 deg back from vertical, vertical FOV ~41 deg: assumed)", fontsize=12)
ax2.set_xlim(-130, 300); ax2.set_ylim(-60, 260); ax2.set_xlabel("y (mm, toward the screen)"); ax2.set_ylabel("z (mm)")
fig.suptitle("Camera view direction vs the screen target (laptop on the same desk)", fontsize=17, fontweight="bold", x=0.02, ha="left")
fig.tight_layout(rect=(0, 0, 1, 0.92))
p = os.path.join(OUT, "06_camera_view.png"); fig.savefig(p, facecolor="white"); print("wrote", p, f"D={D:.1f} reach={reach:.1f}")
