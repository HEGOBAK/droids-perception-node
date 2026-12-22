"""AUDIT R7 / rig gate 10: sim predictions written BEFORE any rig run. Same sim and arms as audit_r6_sim_pred.py (plant G, fw gate, rig_noise 0.2, 100 plant draws), new paths."""
import os, sys, json, math
os.environ["SIM_PRED_GATE"] = "fw"
sys.path.insert(0, "../host")
import numpy as np
from multiprocessing import Pool
import sim; sim.GATE["pred"] = "fw"; sim.TRAIN["rig_noise"] = (0.2, 0.2)
import audit_r1 as a, m15_pred as m
from audit_r1 import ramp
from sim import limit
from target_paths import RandomPath, HoldMovePath
import audit_r6_sim_pred as r6
PROTO = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "protocol_audit_g10_filt0.json")))["paths"]
def path_of(n, pre=0.0):
    """Single source of truth: the protocol JSON's own path entry. Mirrors host make_path: RampPath (smoothstep of the excursion over `ramp` s) when the entry has ramp > 0.
    pre > 0 shifts time so that the first `pre` seconds are the pre-trial countdown (t < 0), for the pre-flight."""
    q = next(q for q in PROTO if q["name"] == n); k = q["path"]; rm = q.get("ramp", 0)
    if k == "still": f = lambda t: q["bearing"]
    elif k == "sine": f = lambda t: q["amp"] * math.sin(2 * math.pi * q["freq"] * t)
    elif k == "triangle": f = lambda t: q["amp"] * (2 / math.pi) * math.asin(math.sin(2 * math.pi * q["freq"] * t))
    elif k == "holdmove": hp = HoldMovePath(q["amp"], q["seed"]); f = lambda t: float(hp.bearing(t))
    elif k == "random": rp = RandomPath(q["amp"], q["max_rate"], q["seed"], q.get("fmax", 0.5)); f = lambda t: float(rp.bearing(t))
    else: raise ValueError(k)
    g = (lambda t: ramp(t / rm) * f(t)) if rm > 0 else f
    return lambda t: g(t - pre)
def ep(x):
    arm, name, seed = x; kind, cfg = r6.ARMS[arm]; cfg = dict(cfg); cal = cfg.pop("cal", 1.0)
    pr = m.ABG(**cfg) if kind == "abg" else m.Learned(os.path.join(r6.OUT, "mlp.npz"))
    kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl")}
    rig = a.g.make("G", "random", seed); rig.path = path_of(name)
    c = m.PredCtl(pr, **kw); c.reset(); th, er, ths, pans = 0.0, [], [], []
    for _ in range(1500):
        sd = rig.read(); th = limit(c.track(sd), th); rig.step(th / cal); er.append(rig.err()); ths.append(th); pans.append(sd['pan_meas'])
    e = np.array(er[150:]); return float(np.sqrt(np.mean(e ** 2))), float(np.mean(np.abs(np.diff(ths[150:])))), float(np.sqrt(np.mean(np.diff(np.array(pans[150:]), 2) ** 2))), float(np.percentile(np.abs(e), 95))
if __name__ == "__main__":
    pool = Pool(8); res = {}
    for name in ("still4", "sine30", "rand3", "rand4", "sine07", "tri20", "hm1", "hm2"):
        for arm in r6.ARMS:
            r = np.array(pool.map(ep, [(arm, name, 800000 + s) for s in range(100)]))
            res[f"{name}|{arm}"] = dict(rms=float(np.median(r[:, 0])), rms_p10=float(np.percentile(r[:, 0], 10)), rms_p90=float(np.percentile(r[:, 0], 90)), act=float(np.median(r[:, 1])), jerk=float(np.median(r[:, 2])), p95=float(np.median(r[:, 3])))
            print(name, arm, {k: round(v, 3) for k, v in res[f"{name}|{arm}"].items()}, flush=True)
    json.dump(res, open("../results/AUDIT/r7_sim_prediction.json", "w"), indent=1)
