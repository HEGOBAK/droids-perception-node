"""AUDIT 2026-12-24 (finding 3): is the corrected plant better than the old one on EVERY metric the sim is used for?
Metrics: (a) drift-corrected RMS error on the rig paths at +0/+60/+120 ms extra latency (rig medians from audit_r1.py RIG),
(b) turntable jerk S3 and command activity S1 on rand1/rand2 at +0 (rig logs as in m15_rig_jerk.py), (c) reversal slack W_rev (audit_plant_slack.py).
Plants: OLD = measured.json before this audit (db 2.0, bl 2.0, gain 1.26); G = R1's refit (0.425/0.85/1.26); FIT = the audit refit (see PLANTS).
Legacy PRED gate, shipped TUNED PRED, same seeds for every plant (paired).   python3 audit_plant_validate.py [n_draws] [--json f]"""
import csv, glob, json, os, sys
import numpy as np
from multiprocessing import Pool
sys.path.insert(0, "../host")
import sim, m15_gate1b as g
from sim import limit
from baselines import PIPred, TUNED, rms
import audit_r1 as r1

NOISE = float(os.environ["RIG_NOISE"]) if "RIG_NOISE" in os.environ else None   # None = whatever the sim samples (TRAIN range 0.4-1.0); R3 validated 0.2
IMU = float(os.environ["IMU_NOISE"]) if "IMU_NOISE" in os.environ else None   # None = sim default (legacy 0.05 until measured.json says otherwise)
PLANTS = {"OLD": dict(deadband=2.0, backlash=2.0, gain=1.26), "G": dict(deadband=0.425, backlash=0.85, gain=1.26),
          "FIT": dict(deadband=0.46, backlash=0.92, gain=1.26), "DB_HEAVY": dict(deadband=0.92, backlash=0.46, gain=1.26), "EQUAL": dict(deadband=0.69, backlash=0.69, gain=1.26), "NEWDEFAULT": dict()}
if os.environ.get("ONLY"): PLANTS = {k: v for k, v in PLANTS.items() if k in os.environ["ONLY"].split(",")}   # NEWDEFAULT = no override: whatever measured.json (+-30 %) now gives
for k, v in PLANTS.items(): g.PLANTS[k] = v


def ep(a):
    plant, name, extra, seed = a
    if "PRED_GATE" in os.environ: sim.GATE["pred"] = os.environ["PRED_GATE"]   # default: the sim default (now "fw")
    rig = g.make(plant, "random", seed); rig.path = r1.path_of(name); rig.p["proc"] += extra
    if NOISE is not None: rig.p["rig_noise"] = NOISE
    if IMU is not None: rig.p["imu_noise"] = IMU
    c = PIPred(**TUNED); c.reset(); th, er, ths, pans = 0.0, [], [], []
    for _ in range(1500):
        th = limit(c.track(rig.read()), th); rig.step(th); er.append(rig.err()); ths.append(th); pans.append(rig.pan)
    pn, tt = np.array(pans[150:]), np.array(ths[150:])
    return rms(np.abs(np.array(er[150:]))), float(np.sqrt(np.mean(np.diff(pn, 2) ** 2))), float(np.mean(np.abs(np.diff(tt))))


def rig_jerk(f, discard=3.0):
    rows = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except Exception: continue
            if d.get("kind") == "sample": rows.append((d["time_s"], d["theta_cmd"], d["pan"]))
    a = np.array(rows); a = a[a[:, 0] > a[0, 0] + 6.0]
    t = np.arange(a[0, 0] + discard, a[-1, 0] - 1.0, 0.02)
    pan = np.interp(t, a[:, 0], a[:, 2]); th = np.interp(t, a[:, 0], a[:, 1])
    return float(np.sqrt(np.mean(np.diff(pan, 2) ** 2))), float(np.mean(np.abs(np.diff(th))))


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 40
    pool = Pool(4); res = {}
    rigj = {"rand1": [], "rand2": []}
    for f in sorted(glob.glob("../results/M15/rig_lat/s[14]_lat0/B01-rand*.csv")):
        rigj["rand1" if "rand1" in f else "rand2"].append(rig_jerk(f))
    rj = {k: np.mean(v, 0) for k, v in rigj.items() if v}
    print("rig S3 jerk / S1 activity (PRED, +0 ms):", {k: np.round(v, 3).tolist() for k, v in rj.items()}, "n trials", {k: len(v) for k, v in rigj.items()})
    for plant in PLANTS:
        res[plant] = {}
        for (name, extra), ref in r1.RIG.items():
            v = np.array(pool.map(ep, [(plant, name, extra, 800000 + s) for s in range(n)]))
            res[plant][f"{name}@{int(extra * 1000)}"] = dict(rig=ref, rms=float(np.median(v[:, 0])), s3=float(np.mean(v[:, 1])), s1=float(np.mean(v[:, 2])))
        print(plant, "done", flush=True)
    print(f"\n{'cell':12s} {'rig':>5s} | " + " | ".join(f"{p:>13s}" for p in PLANTS))
    ok = {p: 0 for p in PLANTS}
    for cell in res[next(iter(PLANTS))]:
        ref = res[next(iter(PLANTS))][cell]["rig"]; row = []
        for p in PLANTS:
            x = res[p][cell]["rms"]; ok[p] += abs(x / ref - 1) <= 0.25; row.append(f"{x:5.2f} ({x / ref - 1:+4.0%})")
        print(f"{cell:12s} {ref:5.2f} | " + " | ".join(f"{r:>13s}" for r in row))
    print("cells within +-25 %:", ok, "/ 8")
    print("\nsmoothness at +0 ms (sim mean over draws vs rig): S3 turntable jerk, S1 command activity (deg/tick)")
    for name in ("rand1", "rand2"):
        print(name, "rig", np.round(rj[name], 3).tolist() if name in rj else "-", " | ".join(f"{p}: S3 {res[p][name + '@0']['s3']:.3f} S1 {res[p][name + '@0']['s1']:.3f}" for p in PLANTS))
    if "--json" in sys.argv: json.dump(dict(res=res, rig_jerk={k: v.tolist() for k, v in rj.items()}), open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
