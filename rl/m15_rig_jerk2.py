"""M15 rig check for smoothness metrics: rig turntable jerk S3 and command activity S1 (20 ms grid) vs the sim on the exact rig paths (plant G, shipped controllers)."""
import csv, glob, json, os, sys
import numpy as np
sys.path.insert(0, "../host")
from target_paths import RandomPath
import m15_gate1b as g
from sim import limit
from baselines import PIPred, PI, TUNED, rms
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)

def rig_trial(f, discard=3.0):
    rows = []
    for r in csv.reader(open(f)):
        if len(r) > 6 and r[3] == "serial" and r[6].startswith("{"):
            try: d = json.loads(r[6])
            except Exception: continue
            if d.get("kind") == "sample": rows.append((d["time_s"], d["theta_cmd"], d["pan"]))
    a = np.array(rows); a = a[a[:, 0] > a[0, 0] + 6.0]          # skip rehome/countdown: first 6 s of samples
    t = np.arange(a[0, 0] + discard, a[-1, 0] - 1.0, 0.02)
    pan = np.interp(t, a[:, 0], a[:, 2]); th = np.interp(t, a[:, 0], a[:, 1])
    return float(np.sqrt(np.mean(np.diff(pan, 2) ** 2))), float(np.mean(np.abs(np.diff(th)))), len(t)

def sim(name, pseed, n=60):
    rp = RandomPath(15.0, 40.0, pseed, 0.5); out = []
    for s in range(900000, 900000 + n):
        rig = g.make("G", "random", s); rig.path = lambda t: float(rp.bearing(t))
        c = PIPred(**TUNED) if name == "PRED" else PI(); c.reset(); th, ths, pans = 0.0, [], []
        for _ in range(1500):
            sd = rig.read(); th = limit(c.track(sd), th); rig.step(th); ths.append(th); pans.append(sd['pan_meas'])
        pn, tt = np.array(pans[150:]), np.array(ths[150:]); out.append((np.sqrt(np.mean(np.diff(pn, 2) ** 2)), np.mean(np.abs(np.diff(tt)))))
    return np.mean(out, 0)

print("[second pass registered in LOG: sim S3 from pan_meas, the IMU-measured pan the rig log records]"); print("RIG (PRED, LAT 0, rand seeds 101/102; 4 trials) S3 turntable jerk, S1 command activity:")
for f in sorted(glob.glob("../results/M15/rig_lat/s[14]_lat0/B01-rand*.csv")): print(" ", os.path.basename(os.path.dirname(f)), os.path.basename(f), rig_trial(f))
print("RIG (M10 night, PID 8/120 and PRED, rand seed 1):")
for f in sorted(glob.glob("../results/M10/night/random-P*-c-random-r*.csv")): print(" ", os.path.basename(f)[:40], rig_trial(f, 3.0))
for name in ("PRED", "PI"):
    for ps in (101, 102, 1): print(f"SIM(pan_meas = what the IMU log shows) plant G {name} path seed {ps}: S3 {sim(name, ps)[0]:.3f} S1 {sim(name, ps)[1]:.3f}")
