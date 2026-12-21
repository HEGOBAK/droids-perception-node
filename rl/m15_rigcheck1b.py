import sys, numpy as np
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_gate1b as g
from sim import build_rig, limit
from baselines import PIPred, PI, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
rp = RandomPath(15.0, 40.0, 1, 0.5)
def ep(name, seed, plant):
    rig = g.make(plant, "random", seed) if plant else build_rig("random", seed)
    rig.path = lambda t: float(rp.bearing(t))
    c = PIPred(**TUNED) if name == "PRED" else PI(); c.reset(); th, er = 0.0, []
    for _ in range(1250):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[50:])))
for plant in ("G", None):
    for name in ("PRED", "PI"):
        r = [ep(name, s, plant) for s in range(600000, 600100)]
        print(f"exact rig path, plant {plant or 'old2/2'} {name:4s} RMS {np.mean(r):.3f} (sd {np.std(r):.2f})  [rig: PRED 1.62/1.92/1.76 biased, 1.03-1.05 no-bias; PI 1.98/1.88/1.96]")
