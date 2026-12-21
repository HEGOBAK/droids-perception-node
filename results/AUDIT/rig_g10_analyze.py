"""AUDIT gate 10 analysis (docs/AUDIT/R7_PREREG.md). From the repo root:
    .venv/bin/python results/AUDIT/rig_g10_analyze.py --block1   # stop-rule check after sessions 1-3
    .venv/bin/python results/AUDIT/rig_g10_analyze.py            # full analysis
Reuses load(), paired(), boot() of rig_g9_analyze.py (same metrics); groups and sim predictions are gate 10's."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ["G9_DIR"] = os.path.join(HERE, "rig_g10")
import rig_g9_analyze as m
at = m.at
SIM = json.load(open(os.path.join(HERE, "r7_sim_prediction.json"))); NAME = {"A": "shipped", "S": "S", "L": "L_mlp"}
IF = ("sine30", "rand3", "rand4"); OOF = ("sine07", "tri20", "hm1", "hm2"); STILL = "still4"

def block1(T):
    B = [t for t in T if t["block"] == 1]; bad = []
    if len(B) < 24: print(f"block 1 incomplete: {len(B)}/24 trials"); return
    for t in B:
        if t["valid"] < 90: bad.append(f"{t['arm']} {t['path']} valid {t['valid']:.0f} %")
    g = lambda arm, p, k="rms": [t[k] for t in B if t["arm"] == arm and t["path"] == p][0]
    fail = [p for p in IF if not (0.7 * SIM[f"{p}|shipped"]["rms"] <= g("A", p) <= 1.3 * SIM[f"{p}|shipped"]["rms"]) or abs(g("A", p, "p95") - SIM[f"{p}|shipped"]["p95"]) > 2.0]
    if len(fail) >= 2: bad.append(f"shipped PRED outside RMS [0.7x,1.3x] or p95 +-2 deg of sim in in-family cells {fail}")
    for x in ("S", "L"):
        worse = [p for p in IF if g(x, p) > 1.5 * g("A", p)]
        if len(worse) >= 2: bad.append(f"arm {x} above 1.5x arm A in {worse}")
    print("block 1 (rig vs sim; OOF cells are informational, not part of the stop rule):")
    for t in B: print(f"  {t['arm']} {t['path']:7s} rms {t['rms']:.2f} p95 {t['p95']:.2f} act {t['act']:.3f} jerk {t['jerk']:.3f}  (sim {SIM[t['path']+'|'+NAME[t['arm']]]['rms']:.2f})")
    print("STOP (prereg 7): " + "; ".join(bad) if bad else "block 1 passes the stop rule; also grep LIMP in the session logs and check peak |pan| <= 20")

def grp(T, name, paths, holm_extra=()):
    print(f"--- {name} ({', '.join(paths)})")
    hs = []
    for hn, x, y in (("H0 S<A", "S", "A"), ("H1 L<S", "L", "S")):
        d = m.paired(T, x, y, paths); diff = d[:, 0] - d[:, 1]; w, p, _ = at.wilcoxon_less_exact(diff); lo, hi = m.boot(diff)
        print(f"{hn}: n={len(diff)} median {np.median(diff):+.3f} mean {diff.mean():+.3f} [{lo:+.3f},{hi:+.3f}] p={p:.4f}"); hs.append((hn, p))
    ps = sorted(hs, key=lambda z: z[1]); print("Holm(2): " + ", ".join(f"{n} p_holm={min(1, p * (2 - k)):.4f}" for k, (n, p) in enumerate(ps)))
    for key in ("act", "jerk"):
        d = m.paired(T, "L", "S", paths, key); rel = (d[:, 0] - d[:, 1]) / np.maximum(d[:, 1], 1e-9); lo, hi = m.boot(rel); print(f"H2 {key} (L-S)/S: median {np.median(rel):+.1%} CI [{lo:+.1%},{hi:+.1%}] (no-rougher if upper <= +5 %)")
    for p in paths:
        d = m.paired(T, "L", "S", (p,)); diff = d[:, 0] - d[:, 1]
        print(f"  {p:7s} L-S median {np.median(diff):+.3f} (n={len(diff)}); medians " + "  ".join(f"{a} {np.median([t['rms'] for t in T if t['arm']==a and t['path']==p]):.2f} [{SIM[f'{p}|'+NAME[a]]['rms']:.2f}]" for a in "ASL"))

def full(T):
    print(f"{len(T)} trials, blocks {sorted({t['block'] for t in T})}")
    grp(T, "IN-FAMILY replication", IF); grp(T, "OUT-OF-FAMILY", OOF)
    for x in ("S", "L"):
        d = m.paired(T, x, "A", (STILL,)); diff = d[:, 0] - d[:, 1]; lo, hi = m.boot(diff); print(f"H3 {STILL} {x}-A: median {np.median(diff):+.3f} CI [{lo:+.3f},{hi:+.3f}] ok if upper <= +0.10")
    print("shipped (A) rig / sim ratio per moving path: " + ", ".join(f"{p} {np.median([t['rms'] for t in T if t['arm']=='A' and t['path']==p])/SIM[p+'|shipped']['rms']:.2f}" for p in IF + OOF))

if __name__ == "__main__":
    T = m.load()
    if not T: sys.exit("no finished sessions in results/AUDIT/rig_g10")
    block1(T) if "--block1" in sys.argv else full(T)
