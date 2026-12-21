"""AUDIT R1 (docs/AUDIT/R1_PREREG.md): sim PRED, legacy vs firmware freshness gate, vs rig medians."""
import sys, math, json
import numpy as np
from multiprocessing import Pool
sys.path.insert(0, "../host")
from target_paths import RandomPath
import sim, m15_gate1b as g
from sim import limit
from baselines import PIPred, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)

def ramp(x): x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)
def path_of(name):
    if name in ("rand1", "rand2"):
        rp = RandomPath(15.0, 40.0, 101 if name == "rand1" else 102, 0.5); return lambda t: float(rp.bearing(t))
    if name == "sine12": return lambda t: ramp(t / 2.0) * 12 * math.sin(2 * math.pi * 0.25 * t)
    if name == "still6": return lambda t: ramp(t / 2.0) * 6.0

def ep(a):
    gate, name, extra, seed = a
    sim.GATE["pred"] = gate
    rig = g.make("G", "random", seed); rig.path = path_of(name); rig.p["proc"] += extra
    c = PIPred(**TUNED); c.reset(); th, er = 0.0, []
    for _ in range(1500):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err())
    return rms(np.abs(np.array(er[150:])))

RIG = {("rand1", 0): 1.76, ("rand2", 0): 1.25, ("rand1", .06): 2.04, ("rand2", .06): 1.55, ("rand1", .12): 2.75, ("rand2", .12): 2.27, ("sine12", 0): 1.52, ("still6", 0): 0.56}
if __name__ == "__main__":
    pool = Pool(8); out = {}; ok = {"old": 0, "fw": 0}
    print("cell            rig   legacy  fw   (median over 100 plant draws; legacy/fw error vs rig)")
    for (name, extra), r in RIG.items():
        row = {}
        for gate in ("old", "fw"):
            v = np.array(pool.map(ep, [(gate, name, extra, 800000 + s) for s in range(100)])); row[gate] = float(np.median(v)); ok[gate] += abs(row[gate] / r - 1) <= 0.25
        out[f"{name}@{int(extra*1000)}"] = dict(rig=r, **row)
        print(f"{name:7s}+{int(extra*1000):3d}ms  {r:5.2f}  {row['old']:5.2f} ({row['old']/r-1:+.0%})  {row['fw']:5.2f} ({row['fw']/r-1:+.0%})", flush=True)
    print("cells within +-25%: legacy", ok["old"], "/8, fw", ok["fw"], "/8")
    json.dump(out, open("../results/AUDIT/r1.json", "w"), indent=1) if __import__("os").makedirs("../results/AUDIT", exist_ok=True) is None else None
