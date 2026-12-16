#!/usr/bin/env python3
"""Collision + clearance check for droids_rig.scad.

Run from anywhere:  python3 checks/rig_check.py      (needs openscad on the PATH, numpy, trimesh, manifold3d)
Optional:           python3 checks/rig_check.py --fit 0.2      (check a fit variant)

What it does
 1. Renders the printed parts and the stand-ins (servo, horn, ESP32 board + headers + jumper housings on ALL
    40 pins, USB-C plug in port A or B, IMU + header + housings, HC-SR04P + bracket, breadboard, cable mast)
    in the world frame with OpenSCAD.
 2. Static check at pan 0: nothing that turns intersects anything else that turns, nothing fixed intersects
    anything fixed (shared volume above 0.01 mm^3 = collision; faces that only touch give zero volume).
 3. Sweep: turns everything on the turntable from -60 to +60 deg in 5-deg steps (positive = CCW from above)
    and checks it against everything fixed: shared volume and minimum clearance (gap).
A 13-14" laptop keyboard deck (300 x 215 x 15) pushed against the base front edge is a fixed part too.
The horn is clamped to the servo shaft, so horn vs servo is reported but not counted as a clearance.
"""
import argparse, itertools, os, subprocess, sys, tempfile
import numpy as np, trimesh, manifold3d as m3d

HERE = os.path.dirname(os.path.abspath(__file__))
SCAD = os.path.join(HERE, "..", "droids_rig.scad")
ap = argparse.ArgumentParser()
ap.add_argument("--fit", type=float, default=None)
ap.add_argument("--step", type=int, default=5)
ap.add_argument("--range", type=int, default=60)
args = ap.parse_args()
TMP = tempfile.mkdtemp(prefix="rigchk_")

def render(name, plug="A"):
    out = os.path.join(TMP, f"{name}_{plug}.stl")
    cmd = ["openscad", "-q", "-o", out, "-D", f'PART="{name}"', "-D", f'PLUG="{plug}"', "-D", "ANGLE=0"]
    if args.fit is not None: cmd += ["-D", f"fit={args.fit}"]
    r = subprocess.run(cmd + [SCAD], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(out): sys.exit(f"openscad failed for {name}: {r.stderr[-500:]}")
    t = trimesh.load(out, force="mesh"); t.merge_vertices()
    return m3d.Manifold(m3d.Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))

FIXED = {"base": "chk_base", "servo": "chk_servo", "breadboard": "chk_bread", "mast": "chk_mast", "laptop_deck": "chk_laptop"}
TURN = {"turntable": "chk_turn", "horn": "chk_horn", "esp32": "chk_esp", "jumpers": "chk_jump", "usb_plug_A": "chk_plug",
        "usb_plug_B": ("chk_plug", "B"), "imu": "chk_imu", "sr04_bracket": "chk_srbr", "sr04": "chk_sr04"}
print("rendering stand-ins ...", flush=True)
fixed = {k: render(v) for k, v in FIXED.items()}
turn = {k: (render(*v) if isinstance(v, tuple) else render(v)) for k, v in TURN.items()}

def shared(a, b): return (a ^ b).volume()
def gap(a, b): return a.min_gap(b, 60.0)
fails = 0
def report(label, v, g=None, tol=0.01, note=""):
    global fails
    ok = v <= tol; fails += (not ok)
    gs = f"   min gap {g:6.2f} mm" if g is not None else ""
    print(f"{'ok  ' if ok else 'FAIL'} {label:<40} shared {v:8.3f} mm^3{gs} {note}")

print("\n== 1. static, pan 0: parts that turn, against each other ==")
for a, b in itertools.combinations(TURN, 2):
    if {a, b} == {"usb_plug_A", "usb_plug_B"}: continue          # alternatives, never both
    report(f"{a} vs {b}", shared(turn[a], turn[b]), gap(turn[a], turn[b]))
h = render("chk_holder")
print(f"   ESP32 board vs its holder (spine/toes/side stops/band posts): min gap {gap(turn['esp32'], h):.2f} mm (= holder clearance)")
print("\n== 1b. static: fixed parts against each other ==")
for a, b in itertools.combinations(FIXED, 2):
    report(f"{a} vs {b}", shared(fixed[a], fixed[b]), gap(fixed[a], fixed[b]))

print(f"\n== 2. sweep {-args.range}..{args.range} deg every {args.step}: turning parts vs fixed parts ==")
worst = {}
for ang in range(-args.range, args.range + 1, args.step):
    for a in TURN:
        ra = turn[a].rotate([0, 0, ang])
        for b in FIXED:
            v = shared(ra, fixed[b]); g = gap(ra, fixed[b])
            w = worst.setdefault((a, b), [0.0, 1e9, None])
            w[0] = max(w[0], v)
            if g < w[1]: w[1], w[2] = g, ang
overall = (1e9, None)
for (a, b), (v, g, ang) in sorted(worst.items(), key=lambda kv: kv[1][1]):
    coupled = (a == "horn" and b == "servo")
    note = "(horn is clamped on the servo shaft: not a clearance)" if coupled else f"(at {ang:+d} deg)"
    report(f"{a} vs {b}", v, g, note=note)
    if not coupled and g < overall[0]: overall = (g, f"{a} vs {b} at {ang:+d} deg")
print(f"\nMIN CLEARANCE turning vs fixed over the sweep: {overall[0]:.2f} mm  ({overall[1]})")
print("ALL CLEAR" if fails == 0 else f"{fails} COLLISION(S)")
sys.exit(1 if fails else 0)
