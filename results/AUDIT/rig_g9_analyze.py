"""AUDIT gate 9 analysis (docs/AUDIT/R6_PREREG.md). From the repo root:
    python3 results/AUDIT/rig_g9_analyze.py --block1     # stop-rule check after sessions 1-3 (prereg section 7)
    python3 results/AUDIT/rig_g9_analyze.py              # full analysis H0-H3 over all finished sessions
Metrics per trial: drift-corrected RMS (host/analyze_trials.py logic), command activity mean|d theta_cmd| per tick and IMU pan jerk (rl/m15_rig_jerk2.py logic)."""
import csv, glob, json, math, os, re, sys
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "host")]
import analyze_trials as at
ARM = {0: "A", 3: "S", 4: "L"}; SIM = json.load(open(os.path.join(ROOT, "results", "AUDIT", "r6_sim_prediction.json"))); MOVING = ("rand1", "rand2", "sine12")

def jerk_act(f, discard=3.0):
    rows = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except Exception: continue
            if d.get("kind") == "sample": rows.append((d["time_s"], d["theta_cmd"], d["pan"]))
    a = np.array(rows); a = a[a[:, 0] > a[0, 0] + 6.0]; t = np.arange(a[0, 0] + discard, a[-1, 0] - 1.0, 0.02)
    pan = np.interp(t, a[:, 0], a[:, 2]); th = np.interp(t, a[:, 0], a[:, 1])
    return float(np.mean(np.abs(np.diff(th)))), float(np.sqrt(np.mean(np.diff(pan, 2) ** 2)))

def load():
    out = []
    for d in sorted(glob.glob(os.path.join(os.environ.get("G9_DIR", os.path.join(ROOT, "results", "AUDIT", "rig_g9")), "s*_filt*")), key=lambda p: int(re.search(r"/s(\d+)_", p).group(1))):
        if not os.path.isdir(d) or not os.path.exists(os.path.join(d, "manifest.json")): continue
        i, f = map(int, re.search(r"/s(\d+)_filt(\d)", d).groups()); man = json.load(open(os.path.join(d, "manifest.json")))
        a = at.parse_args([d, "--drift-correct", "--no-plot"]); res, _ = at.trial_results(d, man, a)
        for r in res:
            act, jk = jerk_act(os.path.join(d, r["file"])); out.append(dict(session=i, block=(i - 1) // 3 + 1, arm=ARM.get(f, 'x'), path=r["path"], rms=r["rms"], p95=r["p95"], valid=r["valid_pct"], act=act, jerk=jk, file=os.path.join(d, r["file"])))
    return out

def block1(T):
    B = [t for t in T if t["block"] == 1]; bad = []
    if len(B) < 12: print(f"block 1 incomplete: {len(B)}/12 trials"); return
    for t in B:
        if t["valid"] < 90: bad.append(f"{t['arm']} {t['path']} valid {t['valid']:.0f} %")
    if not any(t["arm"] == "A" for t in B): print("arm A missing from block 1"); return
    # Amendment 1 (docs/AUDIT/R6_PREREG.md): RMS within [0.7x,1.3x] of sim AND p95 |err| within +-2 deg of sim (results/AUDIT/r6_sim_p95.json), stop if >=2 of 3 moving cells fail either
    P95 = json.load(open(os.path.join(ROOT, "results", "AUDIT", "r6_sim_p95.json")))
    def failcell(p):
        t = [t for t in B if t["arm"] == "A" and t["path"] == p][0]; s = SIM[f"{p}|shipped"]["rms"]
        return not (0.7 * s <= t["rms"] <= 1.3 * s) or abs(t["p95"] - P95[p]["p95"]) > 2.0
    miss = sum(1 for p in MOVING if failcell(p))
    if miss >= 2: bad.append(f"shipped PRED outside RMS [0.7x,1.3x] or p95 +-2 deg of sim in {miss}/3 moving cells")
    g = lambda arm, p: [t["rms"] for t in B if t["arm"] == arm and t["path"] == p][0]
    for x in ("S", "L"):
        if not any(t["arm"] == x for t in B): bad.append(f"arm {x} missing from block 1"); continue
        worse = sum(1 for p in MOVING if g(x, p) > 1.5 * g("A", p))
        if worse >= 2: bad.append(f"arm {x} above 1.5x arm A in {worse}/3 moving cells")
    print("block 1:"); [print(f"  {t['arm']} {t['path']:7s} rms {t['rms']:.2f} act {t['act']:.3f} jerk {t['jerk']:.3f}  (sim {SIM[f'''{t['path']}|{ {'A':'shipped'}.get(t['arm'], 'S' if t['arm']=='S' else 'L_mlp')}''']['rms']:.2f})") for t in B]
    print("STOP (prereg 7): " + "; ".join(bad) if bad else "block 1 passes the stop rule; peak |pan| / LIMP must still be checked in the session logs (grep LIMP results/AUDIT/rig_g9/*.log)")

def paired(T, x, y, paths, key="rms"):
    d = []
    for b in sorted({t["block"] for t in T}):
        for p in paths:
            a = [t[key] for t in T if t["block"] == b and t["path"] == p and t["arm"] == x]; c = [t[key] for t in T if t["block"] == b and t["path"] == p and t["arm"] == y]
            if a and c: d.append((a[0], c[0]))
    return np.array(d)

def boot(v, n=10000, seed=0): r = np.random.default_rng(seed); m = r.choice(v, (n, len(v))).mean(1); return np.percentile(m, 2.5), np.percentile(m, 97.5)

def full(T):
    print(f"{len(T)} trials, blocks {sorted({t['block'] for t in T})}")
    holm = []
    for name, x, y in (("H0 S<A", "S", "A"), ("H1 L<S", "L", "S")):
        d = paired(T, x, y, MOVING); diff = d[:, 0] - d[:, 1]; w, p, _ = at.wilcoxon_less_exact(diff); lo, hi = boot(diff)
        print(f"{name}: n={len(diff)} median diff {np.median(diff):+.3f} deg, mean {diff.mean():+.3f} [{lo:+.3f},{hi:+.3f}], p={p:.4f}"); holm.append((name, p))
    ps = sorted(holm, key=lambda z: z[1]); print("Holm (2 hypotheses): " + ", ".join(f"{n} p_holm={min(1, p * (2 - k)):.4f}" for k, (n, p) in enumerate(ps)))
    for key in ("act", "jerk"):
        d = paired(T, "L", "S", MOVING, key); rel = (d[:, 0] - d[:, 1]) / np.maximum(d[:, 1], 1e-9); lo, hi = boot(rel); print(f"H2 {key} (L-S)/S: median {np.median(rel):+.1%} CI [{lo:+.1%},{hi:+.1%}]  no-rougher if upper <= +5 %")
    for x in ("S", "L"):
        d = paired(T, x, "A", ("still6",)); diff = d[:, 0] - d[:, 1]; lo, hi = boot(diff); print(f"H3 still6 {x}-A: median {np.median(diff):+.3f} CI [{lo:+.3f},{hi:+.3f}]  ok if upper <= +0.10")
    print("per arm/path median rms | act | jerk (sim prediction rms in brackets)")
    for p in ("still6",) + MOVING:
        print(f"  {p:7s}", "  ".join(f"{a} {np.median([t['rms'] for t in T if t['arm']==a and t['path']==p]):.2f}/{np.median([t['act'] for t in T if t['arm']==a and t['path']==p]):.2f}/{np.median([t['jerk'] for t in T if t['arm']==a and t['path']==p]):.2f} [{SIM[f'{p}|'+{'A':'shipped','S':'S','L':'L_mlp'}[a]]['rms']:.2f}]" for a in "ASL" if any(t['arm']==a and t['path']==p for t in T)))

if __name__ == "__main__":
    T = load()
    if not T: sys.exit("no finished sessions in results/AUDIT/rig_g9")
    block1(T) if "--block1" in sys.argv else full(T)
