"""AUDIT gate 11 analysis (docs/AUDIT/R8_PREREG.md). From the repo root:
    .venv/bin/python results/AUDIT/rig_g11_analyze.py --block1   # stop-rule check after sessions 1-3
    .venv/bin/python results/AUDIT/rig_g11_analyze.py            # full analysis
Reuses rig_g10_analyze (same metrics, groups), data dir results/AUDIT/rig_g11. The reference for the block-1 check and the ratio column is the gate-10 RIG median per arm and path."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rig_g10_analyze as g
m = g.m; at = g.at
G11 = os.path.join(HERE, "rig_g11"); G10 = os.path.join(HERE, "rig_g10")
def load(d): os.environ["G9_DIR"] = d; return m.load()
ALL_MOVING = g.IF + g.OOF   # narrowed to the paths actually present in the data (tri20 may be dropped, R8 Amendment 2)
def ref_median(T10):
    return {(a, p): float(np.median([t["rms"] for t in T10 if t["arm"] == a and t["path"] == p])) for a in "ASL" for p in g.IF + g.OOF + (g.STILL,)}
def block1(T, R):
    B = [t for t in T if t["block"] == 1]; bad = []
    NEXP = 3 * len({t["path"] for t in T}); 
    if len(B) < NEXP: print(f"block 1 incomplete: {len(B)}/{NEXP}"); return
    for t in B:
        if t["valid"] < 90: bad.append(f"{t['arm']} {t['path']} valid {t['valid']:.0f} %")
    pick = lambda arm, p: [t["rms"] for t in B if t["arm"] == arm and t["path"] == p][0]
    out = [p for p in g.IF if not (0.7 * R[("A", p)] <= pick("A", p) <= 1.3 * R[("A", p)])]
    if len(out) >= 2: bad.append(f"shipped A RMS outside [0.7x,1.3x] of its gate-10 rig median in IF cells {out}")
    for x in "SL":
        w = [p for p in g.IF if pick(x, p) > 1.5 * pick("A", p)]
        if len(w) >= 2: bad.append(f"arm {x} above 1.5x A in {w}")
    for t in B: print(f"  {t['arm']} {t['path']:7s} rms {t['rms']:.2f} (gate-10 rig median {R[(t['arm'], t['path'])]:.2f}) p95 {t['p95']:.2f} act {t['act']:.3f} jerk {t['jerk']:.3f}")
    print("STOP: " + "; ".join(bad) if bad else "block 1 passes the stop rule; also grep LIMP / check peak |pan| <= 20 in every trial (incl. pre-roll)")
def full(T, R):
    global ALL_MOVING
    have = {t["path"] for t in T}; ALL_MOVING = tuple(p for p in g.IF + g.OOF if p in have); g.OOF = tuple(p for p in g.OOF if p in have)
    print(f"{len(T)} trials, blocks {sorted({t['block'] for t in T})}")
    d = m.paired(T, "S", "A", ALL_MOVING); diff = d[:, 0] - d[:, 1]; w, p, _ = at.wilcoxon_less_exact(diff); lo, hi = m.boot(diff)
    print(f"PRIMARY H0' S<A on all 7 moving paths: n={len(diff)} median {np.median(diff):+.3f} mean {diff.mean():+.3f} [{lo:+.3f},{hi:+.3f}] p={p:.4f}  (gate 10: mean -0.155 IF, -0.273 OOF)")
    for nm, P in (("random paths (rand3, rand4)", ("rand3", "rand4")), ("sine30", ("sine30",)), ("OOF (sine07, tri20, hm1, hm2)", g.OOF)):
        d = m.paired(T, "L", "S", P); diff = d[:, 0] - d[:, 1]
        try: w, p, _ = at.wilcoxon_less_exact(diff)
        except Exception: p = float("nan")
        lo, hi = m.boot(diff); print(f"SECONDARY L-S {nm}: n={len(diff)} median {np.median(diff):+.3f} mean {diff.mean():+.3f} [{lo:+.3f},{hi:+.3f}] one-sided p(L<S)={p:.4f}")
    for key in ("act", "jerk"):
        d = m.paired(T, "L", "S", ALL_MOVING, key); rel = (d[:, 0] - d[:, 1]) / np.maximum(d[:, 1], 1e-9); lo, hi = m.boot(rel); print(f"H2 {key} (L-S)/S all moving: median {np.median(rel):+.1%} CI [{lo:+.1%},{hi:+.1%}]")
    for x in ("S", "L"):
        d = m.paired(T, x, "A", (g.STILL,)); diff = d[:, 0] - d[:, 1]; lo, hi = m.boot(diff); print(f"H3 {g.STILL} {x}-A: median {np.median(diff):+.3f} CI [{lo:+.3f},{hi:+.3f}] ok if upper <= +0.10")
    print("per path median RMS A / S / L at placement 2 (gate-10 rig median in brackets)")
    for p in (g.STILL,) + ALL_MOVING:
        print(f"  {p:7s}", "  ".join(f"{a} {np.median([t['rms'] for t in T if t['arm']==a and t['path']==p]):.2f} [{R[(a,p)]:.2f}]" for a in "ASL"))
if __name__ == "__main__":
    R = ref_median(load(G10)); T = load(G11)
    if not T: sys.exit("no finished sessions in results/AUDIT/rig_g11")
    block1(T, R) if "--block1" in sys.argv else full(T, R)
