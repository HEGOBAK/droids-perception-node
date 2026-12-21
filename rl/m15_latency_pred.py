"""Sim prediction (written before the rig experiment): extra camera-result latency on the exact rig random path, plant G, shipped controllers."""
import sys, numpy as np
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_gate1b as g
from sim import limit
from baselines import PIPred, PI, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
rp = RandomPath(15.0, 40.0, 1, 0.5)
def ep(name, seed, extra):
    rig = g.make("G", "random", seed); rig.path = lambda t: float(rp.bearing(t)); rig.p["proc"] = rig.p["proc"] + extra
    c = PIPred(**TUNED) if name == "PRED" else PI(); c.reset(); th, er = 0.0, []
    for _ in range(1250):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[50:])))
base = {n: np.array([ep(n, s, 0.0) for s in range(700000, 700100)]) for n in ("PRED", "PI")}
for extra in (0.0, 0.06, 0.12):
    for n in ("PRED", "PI"):
        r = np.array([ep(n, s, extra) for s in range(700000, 700100)]); d = r - base[n]
        print(f"extra {extra*1000:.0f} ms {n:4s} RMS {r.mean():.3f}  delta {d.mean():+.3f} (se {d.std()/10:.3f})")
