"""AUDIT R6: sim predictions for the rig gate (docs/AUDIT/R6_PREREG.md), written BEFORE any rig run. Arms: shipped PRED, S (pooled classic), L_mlp.
Best-fit sim (plant G, firmware gate, rig_noise 0.2), rig paths (ramped as in the protocols), 100 plant draws, rig trial = 30 s, first 3 s dropped."""
import os, sys, json
os.environ["SIM_PRED_GATE"] = "fw"
import numpy as np
from multiprocessing import Pool
import sim; sim.GATE["pred"] = "fw"; sim.TRAIN["rig_noise"] = (0.2, 0.2)
import audit_r1 as a, m15_pred as m
from sim import limit
P = json.load(open("../results/AUDIT/r4/params.json")); OUT = "../results/AUDIT/r4"
SHIP = dict(alpha=0.7, beta=0.7, gamma=0.1, kp=3.5, ki=10, L0=0.0, lead=0.025, ff=0.75, bl=2, cal=1.0)
ARMS = {"shipped": ("abg", SHIP), "S": ("abg", P["S"]), "L_mlp": ("mlp", P["L_mlp"])}
def ep(x):
    arm, name, seed = x; kind, cfg = ARMS[arm]; cfg = dict(cfg); cal = cfg.pop("cal", 1.0)
    pr = m.ABG(**cfg) if kind == "abg" else m.Learned(os.path.join(OUT, "mlp.npz"))
    kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl")}
    rig = a.g.make("G", "random", seed); rig.path = a.path_of(name)
    c = m.PredCtl(pr, **kw); c.reset(); th, er, ths, pans = 0.0, [], [], []
    for _ in range(1500):
        sd = rig.read(); th = limit(c.track(sd), th); rig.step(th / cal); er.append(rig.err()); ths.append(th); pans.append(sd['pan_meas'])   # jerk from pan_meas = what the rig IMU log shows (M15 gate 7 second pass)
    e = np.array(er[150:]); return float(np.sqrt(np.mean(e ** 2))), float(np.mean(np.abs(np.diff(ths[150:])))), float(np.sqrt(np.mean(np.diff(np.array(pans[150:]), 2) ** 2)))
if __name__ == "__main__":
    pool = Pool(8); res = {}
    for name in ("rand1", "rand2", "sine12", "still6"):
        for arm in ARMS:
            r = np.array(pool.map(ep, [(arm, name, 800000 + s) for s in range(100)])); res[f"{name}|{arm}"] = dict(rms=float(np.median(r[:, 0])), rms_p10=float(np.percentile(r[:, 0], 10)), rms_p90=float(np.percentile(r[:, 0], 90)), act=float(np.median(r[:, 1])), jerk=float(np.median(r[:, 2])))
            print(name, arm, {k: round(v, 3) for k, v in res[f"{name}|{arm}"].items()}, flush=True)
    json.dump(res, open("../results/AUDIT/r6_sim_prediction.json", "w"), indent=1)
