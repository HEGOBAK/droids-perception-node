import sys, numpy as np
from multiprocessing import Pool
import audit_r1 as a, sim
from sim import limit
from baselines import PIPred, TUNED, rms
def ep(args):
    name, scale, seed = args
    sim.GATE["pred"] = "old"
    rig = a.g.make("G", "random", seed); rig.path = a.path_of(name); rig.p["rig_noise"] = scale
    c = PIPred(**TUNED); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[150:])))
if __name__ == "__main__":
    pool = Pool(8)
    for scale in (0.0, 0.2, 1.0):
        print("rig_noise", scale, {n: round(float(np.median(pool.map(ep, [(n, scale, 800000 + s) for s in range(100)]))), 2) for n in ("still6", "rand1", "rand2", "sine12")}, "rig: still6 .56 rand1 1.76 rand2 1.25 sine12 1.52", flush=True)
