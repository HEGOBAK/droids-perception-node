#!/usr/bin/env python3
"""Printability checks for every STL in mount/stl (and the fit variants).

For each file: one watertight body, sits on z = 0, fits the A1 mini (180 mm cube), and the facet scan:
  * overhang  = a downward-facing facet steeper than 45 deg from vertical (normal_z < -cos 45) that is not on the bed
  * ceiling   = an almost horizontal downward facet (normal_z < -0.98) not on the bed: a bridge.
Ceilings are grouped into connected patches; the patch's short side is its bridge span.
Run: python3 checks/stl_check.py   (needs numpy + trimesh)
"""
import glob, os, sys
import numpy as np, trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "stl")
COS45 = np.cos(np.radians(45))
bad = 0
files = sorted(glob.glob(os.path.join(ROOT, "*.stl"))) + sorted(glob.glob(os.path.join(ROOT, "*", "*.stl")))
print(f"{'file':<34}{'bodies':>7}{'watertight':>11}{'zmin':>7}{'size x*y*z (mm)':>24}{'vol cm3':>9}{'overhang mm2':>14}{'max bridge':>11}")
for f in files:
    m = trimesh.load(f, force="mesh")
    bodies = len(m.split(only_watertight=False))
    lo, hi = m.bounds
    size = hi - lo
    n = m.face_normals; a = m.area_faces
    fz = m.triangles[:, :, 2]
    on_bed = np.all(fz < lo[2] + 1e-3, axis=1)
    over = (n[:, 2] < -COS45 + 1e-6) & ~on_bed
    ceil = (n[:, 2] < -0.98) & ~on_bed
    over_area = a[over & ~ceil].sum()
    span = 0.0
    if ceil.any():
        sub = m.submesh([np.where(ceil)[0]], append=True)
        for part in sub.split(only_watertight=False):
            pts = part.vertices[:, :2] - part.vertices[:, :2].mean(0)
            # short side of the patch (principal axes)
            ev = np.linalg.svd(pts, full_matrices=False)[2]
            proj = pts @ ev.T
            ext = proj.max(0) - proj.min(0)
            span = max(span, float(ext.min()))
    ok = (bodies == 1 and m.is_watertight and abs(lo[2]) < 1e-3 and np.all(size <= 180) and over_area < 1.0 and span <= 10)
    bad += (not ok)
    rel = os.path.relpath(f, ROOT)
    print(f"{rel:<34}{bodies:>7}{str(m.is_watertight):>11}{lo[2]:>7.2f}{'%.1f x %.1f x %.1f' % tuple(size):>24}{m.volume/1000:>9.1f}"
          f"{over_area:>14.2f}{span:>11.2f}  {'ok' if ok else 'FAIL'}")
print("ALL PRINTABLE" if bad == 0 else f"{bad} FILE(S) FAILED")
sys.exit(1 if bad else 0)
