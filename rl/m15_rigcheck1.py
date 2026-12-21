import json, numpy as np
import m15_gate1b as g
from sim import build_rig, limit
from baselines import PIPred, PI, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
def ep(name, kind, seed, plant):
    rig = g.make(plant, kind, seed) if plant else build_rig(kind, seed)
    c = PIPred(**TUNED) if name == "PRED" else PI(); c.reset(); th, er = 0.0, []
    for _ in range(1000):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[50:])))
for plant in ("G", None):
    for name in ("PRED", "PI"):
        for kind in ("random", "still"):
            r = [ep(name, kind, s, plant) for s in range(600000, 600100)]
            print(f"plant {plant or 'old2/2'} {name:4s} {kind:6s} RMS {np.mean(r):.3f} (sd {np.std(r):.2f})")
