"""Sim prediction for the exact rig protocol of docs/protocol_m15_lat*.json (random seeds 101,102, 30 s, discard 3 s, plant G, shipped PRED T5 gains)."""
import sys, numpy as np
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_gate1b as g
from sim import limit
from baselines import PIPred, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
def ep(path_seed, seed, extra):
    rp = RandomPath(15.0, 40.0, path_seed, 0.5); rig = g.make("G", "random", seed); rig.path = lambda t: float(rp.bearing(t)); rig.p["proc"] += extra
    c = PIPred(**TUNED); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[150:])))
for extra in (0.0, 0.06, 0.12):
    for ps in (101, 102):
        r = np.array([ep(ps, s, extra) for s in range(800000, 800100)]); print(f"extra {extra*1000:3.0f} ms path seed {ps}: sim PRED RMS {r.mean():.2f} (sd across plant draws {r.std():.2f})")
