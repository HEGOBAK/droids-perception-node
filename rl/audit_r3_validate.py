import numpy as np, sim
from multiprocessing import Pool
import audit_r1 as a
sim.GATE["pred"] = "fw"
def ep(args):
    name, seed = args
    sim.GATE["pred"] = "fw"
    rig = a.g.make("G", "random", seed); rig.path = a.path_of(name); rig.p["rig_noise"] = 0.2
    c = a.PIPred(**a.TUNED); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        th = a.limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return a.rms(np.abs(np.array(er[150:])))
if __name__ == "__main__":
    pool = Pool(8)
    print({n: (round(float(np.median(pool.map(ep, [(n, 800000 + s) for s in range(100)]))), 2), r) for n, r in (("still6", .56), ("rand1", 1.76), ("rand2", 1.25), ("sine12", 1.52))})
