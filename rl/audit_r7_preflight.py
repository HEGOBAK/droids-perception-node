"""AUDIT R7 pre-flight (standing rule: every protocol path keeps >= 2 deg peak margin to the limits). Sim peak |command| (firmware LIMIT 20) and peak |pan| (LIMP 22) per arm x path,
per plant draw (command and pan: whole trial INCLUDING a 1 s pre-roll (t<0) and the ramp; clamped ticks before t=3 s reported), reported as the 95th percentile over 40 draws. FAIL if p95 peak command > 18 or p95 peak pan > 20 for any arm. Exit code 1 on FAIL. Usage: python audit_r7_preflight.py [path ...]"""
import os, sys, json, math
os.environ["SIM_PRED_GATE"] = "fw"
sys.path.insert(0, "../host")
import numpy as np
from multiprocessing import Pool
import sim; sim.GATE["pred"] = "fw"; sim.TRAIN["rig_noise"] = (0.2, 0.2)
import audit_r1 as a, m15_pred as m
from sim import limit
import audit_r7_sim_pred as r7
import audit_r6_sim_pred as r6
CMD_MAX, PAN_MAX, MARGIN = 20.0, 22.0, 2.0
def ep(x):
    arm, name, seed = x; kind, cfg = r6.ARMS[arm]; cfg = dict(cfg); cal = cfg.pop("cal", 1.0)
    pr = m.ABG(**cfg) if kind == "abg" else m.Learned(os.path.join(r6.OUT, "mlp.npz"))
    kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl")}
    rig = r7.a.g.make("G", "random", seed); PRE = 1.0; _p = r7.path_of(name, PRE); SC = float(os.environ.get('SCALE', '1.0')); rig.path = (lambda t: SC * _p(t))   # SCALE = worst-case true/nominal bearing scale (gate 11: distance uncertainty)   # first 1 s = pre-trial countdown (t<0), as on the rig
    c = m.PredCtl(pr, **kw); c.reset(); th, ths, pans = 0.0, [], []
    for _ in range(1500 + 50):
        sd = rig.read(); th = limit(c.track(sd), th); rig.step(th / cal); ths.append(th); pans.append(sd['pan_meas'])
    return float(np.max(np.abs(ths))), float(np.max(np.abs(pans))), float(np.sum(np.abs(ths[:200]) >= 19.5))   # cmd peak over the SCORED window (after 3 s); pan peak over all; pre-roll clamped ticks reported
if __name__ == "__main__":
    names = sys.argv[1:] or ["still4", "sine30", "rand3", "rand4", "sine07", "tri20", "hm1", "hm2"]
    pool = Pool(8); bad = []
    for n in names:
        for arm in r6.ARMS:
            r = np.array(pool.map(ep, [(arm, n, 800000 + s) for s in range(40)])); pc, pp = np.percentile(r[:, 0], 95), np.percentile(r[:, 1], 95)
            ok = pc <= CMD_MAX - MARGIN and pp <= PAN_MAX - MARGIN; print(f"{n:7s} {arm:8s} preroll clamped ticks med {np.median(r[:,2]):.0f}  p95 peak cmd {pc:5.1f} (<= {CMD_MAX-MARGIN})  p95 peak pan {pp:5.1f} (<= {PAN_MAX-MARGIN})  {'ok' if ok else 'FAIL'}", flush=True)
            if not ok: bad.append((n, arm))
    print("PREFLIGHT " + ("FAIL " + str(bad) if bad else "PASS")); sys.exit(1 if bad else 0)
