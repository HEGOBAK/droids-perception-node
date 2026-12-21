"""Decision rule of the M11b selection smoke (docs/protocol_m11b_smoke_abab.json): paired (block, path) RL - PRED, drift-corrected RMS (analyze_trials), kick, travel ratio, peak.
python3 host/smoke_pairs.py results/M11b_smoke_abab_d1"""
import sys, os, json, argparse, types
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..", "rl"), "/private/tmp/claude-501/s/395574780289/scratchpad"]
import analyze_trials as at_
from analyze_sysid import Log
from summ import summ
RLM = sys.argv[2] if len(sys.argv) > 2 else "RL"; d = sys.argv[1]; m = json.load(open(os.path.join(d, "manifest.json")))
a = types.SimpleNamespace(pan="pan", time_col="time_s", valid_col=None, columns=None, pan_sign=1.0, drift_correct=True, include_pilot=False)
res, miss = at_.trial_results(d, m, a)
R = {(r["block"], r["path"], r["mode"]): r for r in res}
extra = {}; prev = None
for p in m["plan"]:
    f = os.path.join(d, p["file"])
    if os.path.exists(f):
        l = Log(f); run = l.fphase == "run"; cd = l.fphase == "countdown"
        t0 = l.to_device(l.ft[run][[0]])[0]; tc = l.to_device(l.ft[cd][[0]])[0]
        extra[(p["block"], p["path"], p["mode"])] = dict(peak=float(np.abs(l.pan[(l.t >= t0) & (l.t <= t0 + 30)]).max()), kick=float(np.abs(l.pan[l.t < tc]).max()), prev=prev, tv=summ(f)["tv_mean"], limp=summ(f)["limp"])
    prev = p["mode"]
paths = sorted({k[1] for k in R}); blocks = sorted({k[0] for k in R})
print(f"{'path':7s} pair diffs RL-PRED (deg) per block | median | PRED med | RL med | travel RL/PRED | peak RL | max kick RL / PRED")
wins = 0; out = {}
for pth in paths:
    dd = [R[(b, pth, RLM)]["rms"] - R[(b, pth, "PRED")]["rms"] for b in blocks if (b, pth, RLM) in R and (b, pth, "PRED") in R]
    pr = [R[(b, pth, "PRED")]["rms"] for b in blocks if (b, pth, "PRED") in R]; rl = [R[(b, pth, RLM)]["rms"] for b in blocks if (b, pth, RLM) in R]
    tvr = np.mean([extra[(b, pth, RLM)]["tv"] for b in blocks]) / max(np.mean([extra[(b, pth, "PRED")]["tv"] for b in blocks]), 1e-9)
    pk = max(extra[(b, pth, RLM)]["peak"] for b in blocks); kr = max(extra[(b, pth, RLM)]["kick"] for b in blocks); kp = max(extra[(b, pth, "PRED")]["kick"] for b in blocks)
    med = float(np.median(dd)); out[pth] = med
    print(f"{pth:7s} {np.round(dd, 2)} | {med:+.2f} | {np.median(pr):.2f} | {np.median(rl):.2f} | {tvr:.2f} | {pk:.1f} | {kr:.1f} / {kp:.1f}")
mv = [p for p in paths if not p.startswith("still")]
print("moving paths won (pair-median RL<PRED):", sum(out[p] < 0 for p in mv), "of", len(mv), "| still diff", [round(out[p], 2) for p in paths if p.startswith("still")])
print("LIMP:", [k for k, v in extra.items() if v["limp"]], "| missing:", miss)
