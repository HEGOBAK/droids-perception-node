"""Sim prediction (written before the firmware port / rig run) for 3 arms with the SHIPPED PRED control gains and only the filter swapped: PRED, BANK (gate-5 members, lam 4, r 0.1), ABGsm (beta,gamma x0.5). Plant G, no calibration, rig paths."""
import sys, numpy as np
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_gate1b as g, m15_pred as m
from sim import limit
from baselines import TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
def path_of(kind, ps):
    if kind == "RR": rp = RandomPath(15.0, 40.0, ps, 0.5); return lambda t: float(rp.bearing(t))
    if kind == "S12": ph = 0.0; return lambda t: 12 * np.sin(2 * np.pi * 0.25 * t) * min(t / 2.0, 1.0)
    return lambda t: 6.0 * min(t / 2.0, 1.0)
def run(arm, kind, ps, s):
    rig = g.make("G", "random", s); rig.path = path_of(kind, ps)
    kw = {k: TUNED[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl")}
    pr = m.Bank(lam=4.0, r=0.1) if arm == "BANK" else m.ABG(TUNED["alpha"], TUNED["beta"] * (0.5 if arm == "ABGsm" else 1), TUNED["gamma"] * (0.5 if arm == "ABGsm" else 1))
    c = m.PredCtl(pr, **kw); c.reset(); th, er, ths, pans = 0.0, [], [], []
    for _ in range(1500):
        sd = rig.read(); th = limit(c.track(sd), th); rig.step(th); er.append(rig.err()); ths.append(th); pans.append(sd["pan_meas"])
    e = np.array(er[150:]); e = e - e.mean() if False else e; pn = np.array(pans[150:])
    return rms(np.abs(e)), float(np.mean(np.abs(np.diff(ths[150:])))), float(np.sqrt(np.mean(np.diff(pn, 2) ** 2)))
if __name__ == "__main__":
    for kind, pss in (("RR", (101, 102)), ("S12", (0,)), ("still", (0,))):
        base = None
        for arm in ("PRED", "ABGsm", "BANK"):
            r = np.array([[run(arm, kind, ps, s) for s in range(1400000, 1400040)] for ps in pss]).reshape(-1, 3).mean(0)
            if base is None: base = r
            print(f"{kind:5s} {arm:6s} E {r[0]:.3f} ({r[0]/base[0]:.2f}x)  S1 {r[1]:.3f} ({r[1]/base[1]:.2f}x)  S3 {r[2]:.3f} ({r[2]/base[2]:.2f}x)", flush=True)
