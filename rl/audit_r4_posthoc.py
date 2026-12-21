"""POST-HOC (not pre-registered): L_mlp vs the pooled classic S (same training mixture, no family knowledge)."""
import json, os, numpy as np
from multiprocessing import Pool
import audit_r4 as r
if __name__ == "__main__":
    P = json.load(open(os.path.join(r.OUT, "params.json"))); pool = Pool(8); rng = np.random.default_rng(0)
    for kind in r.TEST_KINDS:
        a = np.array(pool.map(r.episode, [(kind, s, {"type": "abg"}, P["S"]) for s in r.TEST_SEEDS])); b = np.array(pool.map(r.episode, [(kind, s, {"type": "learned", "npz": os.path.join(r.OUT, "mlp.npz")}, P["L_mlp"]) for s in r.TEST_SEEDS]))
        print(kind, "L_mlp - S: " + "  ".join(f"{n} {r.boot(b[:, j] - a[:, j], rng)[0]:+.3f} [{r.boot(b[:, j] - a[:, j], rng)[1]:+.3f},{r.boot(b[:, j] - a[:, j], rng)[2]:+.3f}]" for n, j in (("rms", 0), ("act", 1), ("jerk", 3))), flush=True)
