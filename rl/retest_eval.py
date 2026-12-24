"""R10 section 3-5: ONE-SHOT evaluation on test seeds 300000..300199 (paired across arms), 6 fixed plants x in-family + out-of-family paths.
    python3 retest_eval.py [n_draws=200] -> ../results/R10/eval_raw.json, eval_report.txt
Arms: PI, A (shipped), S, BAR, RL seeds r10_s0..s4 (runs/). Pass rule evaluated exactly as docs/AUDIT/R10_RETEST_PREREG.md section 5."""
import sys, json, os, glob
import numpy as np
from multiprocessing import Pool
import retest_common as C
HERE = os.path.dirname(os.path.abspath(__file__))
S_CFG = json.load(open(os.path.join(HERE, "..", "results", "AUDIT", "r4", "params.json")))["S"]; S_CAL = S_CFG.pop("cal")
A_CFG = json.load(open(os.path.join(HERE, "pred_params.json")))["pipred"]
BAR = json.load(open(os.path.join(HERE, "bar_params.json"))); BAR_CFG, BAR_CAL = BAR["pipred"], BAR["cal"]
RUNS = sorted(glob.glob(os.path.join(HERE, "runs", "r10_s[0-9]")))
def job(a):
    arm, plant, path, seed = a
    if arm == "PI": return C.classic(dict(kp=5, ki=40), 1.0, plant, path, seed, pi_only=True)
    if arm == "A": return C.classic(A_CFG, 1.0, plant, path, seed)
    if arm == "S": return C.classic(S_CFG, S_CAL, plant, path, seed)
    if arm == "BAR": return C.classic(BAR_CFG, BAR_CAL, plant, path, seed)
    return C.rl(os.path.join(HERE, "runs", arm), plant, path, seed)
def boot(d, n=4000, rng=np.random.default_rng(0)):
    d = np.asarray(d); m = rng.choice(d, (n, len(d))).mean(1); return float(d.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))
if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 200; seeds = list(range(300000, 300000 + N))
    arms = ["PI", "A", "S", "BAR"] + [os.path.basename(r) for r in RUNS]
    paths = C.PATHS_IF + list(C.PATHS_OOF)
    jobs = [(a, p, q, s) for a in arms for p in C.PLANTS for q in paths for s in seeds]
    with Pool(8) as P: out = P.map(job, jobs, chunksize=64)
    R = {}
    for (a, p, q, s), m in zip(jobs, out): R.setdefault((a, p, q), []).append(m)
    json.dump({"|".join(k): v for k, v in R.items()}, open("../results/R10/eval_raw.json", "w"))
    g0 = lambda a, p, q, k: np.array([m[k] for m in R[(a, p, q)]])
    CMP = {p: min(["S", "BAR"], key=lambda x: np.mean([g0(x, p, q, "rms").mean() for q in ["rand1", "rand2", "sine12"]])) for p in C.PLANTS}   # Amendment 1: comparator = the stronger of S and BAR on that plant (pooled moving mean, test seeds; only makes RL's job harder)
    g = lambda a, p, q, k: g0(CMP[p] if a == "CMP" else a, p, q, k)
    L = []; rl = [a for a in arms if a.startswith("r10_")]; moving = ["rand1", "rand2", "sine12"]
    L.append("comparator per plant (stronger of S, BAR): " + str(CMP))
    L.append(f"n paired draws per cell {N}; seeds 300000..; RL runs {rl}")
    L.append("MEAN RMS (deg) per plant, pooled over rand1/rand2/sine12 | still6 | OOF pooled:")
    for p in C.PLANTS:
        row = []
        for a in arms:
            pm = np.mean([g(a, p, q, "rms").mean() for q in moving]); st = g(a, p, "still6", "rms").mean(); oo = np.mean([g(a, p, q, "rms").mean() for q in C.PATHS_OOF])
            row.append(f"{a}: {pm:.3f}|{st:.3f}|{oo:.3f}")
        L.append(f"{p:12s} " + "  ".join(row))
    L.append("\nPAIRED RL - BAR (deg; mean [95% CI]) pooled moving, still6, per-seed and per plant:")
    verdict = {}
    for a in rl:
        for p in C.PLANTS:
            dm = np.mean([g(a, p, q, "rms") - g("CMP", p, q, "rms") for q in moving], axis=0); ds = g(a, p, "still6", "rms") - g("CMP", p, "still6", "rms")
            bm, bl, bh = boot(dm); sm, sl, sh = boot(ds)
            tr = float(np.mean([g(a, p, q, "travel").mean() / g("CMP", p, q, "travel").mean() for q in moving]))
            verdict[(a, p)] = (bm <= -0.10 and bh < 0, sh <= 0.10, tr <= 1.5, [float(np.mean(g(a, p, q, "rms") - g("CMP", p, q, "rms")) < 0) for q in moving])
            L.append(f"{a} {p:12s} moving {bm:+.3f} [{bl:+.3f},{bh:+.3f}]  still6 {sm:+.3f} [{sl:+.3f},{sh:+.3f}]  travel x{tr:.2f}  cond1 {verdict[(a,p)][0]}")
    L.append("\nSEED-MEAN model (mean of per-draw RL diff over seeds) per plant:")
    cond3 = cond4 = cond5 = True
    for p in C.PLANTS:
        dm = np.mean([np.mean([g(a, p, q, "rms") - g("CMP", p, q, "rms") for q in moving], axis=0) for a in rl], axis=0)
        ds = np.mean([g(a, p, "still6", "rms") - g("CMP", p, "still6", "rms") for a in rl], axis=0)
        per = {q: float(np.mean([g(a, p, q, "rms").mean() - g("CMP", p, q, "rms").mean() for a in rl])) for q in moving}
        cond3 &= all(v < 0 for v in per.values()); cond4 &= boot(ds)[2] <= 0.10
        cond5 &= np.mean([np.mean([g(a, p, q, "travel").mean() / g("CMP", p, q, "travel").mean() for q in moving]) for a in rl]) <= 1.5
        L.append(f"{p:12s} moving {boot(dm)[0]:+.3f} [{boot(dm)[1]:+.3f},{boot(dm)[2]:+.3f}] still6 {boot(ds)[0]:+.3f} [{boot(ds)[1]:+.3f},{boot(ds)[2]:+.3f}] per-path {per}")
    c12 = all(v[0] for v in verdict.values())
    L.append(f"\nPASS RULE: cond1+2 (every seed, every plant, <=-0.10 and CI<0) {c12} | cond3 (seed-mean sign on each path, each plant) {cond3} | cond4 still veto {cond4} | cond5 travel {cond5}")
    L.append("OVERALL: " + ("YES (sim only)" if c12 and cond3 and cond4 and cond5 else "NO"))
    L.append("\nUNVALIDATED secondary metrics (sim jerk +40 %, activity +25 % vs rig) mean over plants P1-P6, moving paths: arm  S3 jerk  S1 activity")
    for a in arms: L.append(f"{a:8s} " + "  ".join(f"{np.mean([g(a, p, q, k).mean() for p in C.PLANTS for q in moving]):.3f}" for k in ("s3", "s1")))
    open("../results/R10/eval_report.txt", "w").write("\n".join(L)); print("\n".join(L))
