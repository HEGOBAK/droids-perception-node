"""AUDIT R6 amendment 1: sim p95 |error| for shipped PRED (same setup as audit_r6_sim_pred.py), written BEFORE any rig run."""
import os, json
os.environ["SIM_PRED_GATE"] = "fw"
import numpy as np
from multiprocessing import Pool
import sim; sim.GATE["pred"] = "fw"; sim.TRAIN["rig_noise"] = (0.2, 0.2)
import audit_r1 as a, m15_pred as m
from sim import limit
import audit_r6_sim_pred as r6
def ep(x):
    name, seed = x; kind, cfg = r6.ARMS["shipped"]; cfg = dict(cfg); cal = cfg.pop("cal", 1.0)
    pr = m.ABG(**cfg); kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl")}
    rig = a.g.make("G", "random", seed); rig.path = a.path_of(name)
    c = m.PredCtl(pr, **kw); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        sd = rig.read(); th = limit(c.track(sd), th); rig.step(th / cal); er.append(rig.err())
    return float(np.percentile(np.abs(np.array(er[150:])), 95))
if __name__ == "__main__":
    pool = Pool(8); res = {}
    for n in ("rand1", "rand2", "sine12"):
        r = np.array(pool.map(ep, [(n, 800000 + s) for s in range(100)])); res[n] = dict(p95=float(np.median(r)), p10=float(np.percentile(r, 10)), p90=float(np.percentile(r, 90))); print(n, res[n], flush=True)
    json.dump(res, open("../results/AUDIT/r6_sim_p95.json", "w"), indent=1)
