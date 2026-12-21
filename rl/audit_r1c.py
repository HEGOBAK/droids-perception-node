import numpy as np, audit_r1 as a, sim
from multiprocessing import Pool
from sim import limit
from baselines import PIPred, TUNED, rms
def ep(args):
    name, extra, scale, seed = args
    sim.GATE["pred"] = __import__("os").environ.get("GATE", "old")
    rig = a.g.make("G", "random", seed); rig.path = a.path_of(name); rig.p["rig_noise"] = scale; rig.p["proc"] += extra
    c = PIPred(**TUNED); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[150:])))
if __name__ == "__main__":
    pool = Pool(8)
    for scale in (0.2,):
        for n in ("rand1", "rand2"):
            print(scale, n, [round(float(np.median(pool.map(ep, [(n, e, scale, 800000 + s) for s in range(100)]))), 2) for e in (0, .06, .12)], "rig", a.RIG[(n,0)], a.RIG[(n,.06)], a.RIG[(n,.12)], flush=True)
