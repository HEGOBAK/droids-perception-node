"""M15 gate 4a: oracle target state (docs/M15/GATE1_PREREG.md, Gate 4a).
    python m15_gate4a.py train | test
"""
import json, math, os, sys
from multiprocessing import Pool
import numpy as np
import os; os.environ['SIM_PRED_GATE']='fw'
import sim; sim.GATE['pred']='fw'; sim.TRAIN['rig_noise']=(0.2,0.2)   # AUDIT R2 best-fit sim
import m15_gate1b as g
from baselines import PIPred, TUNED, SIGN, KP, KI, LOST_S, rms
from sim import DT, LIMIT, E_TO_DEG, limit, is_fresh
from m15_gate3a import FINE

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "..", "results", "AUDIT", "r2_oracle")
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)


class OraclePred(PIPred):
    """PIPred whose target state (w, v, acc) is the TRUE state now. Ground truth is used here only as an oracle for a ceiling, never in a deployable controller."""
    def __init__(self, path, **kw):
        super().__init__(**kw); self.path = path

    def track(self, s):
        now, pan = s["now"], s["pan_meas"]; p = self.path; h = 0.01
        self.w = p(now); self.v = (p(now + h) - p(max(now - h, 0))) / (2 * h); self.acc = (p(now + h) - 2 * p(now) + p(max(now - h, 0))) / (h * h); self.tw = now; self.have = True
        self.last_target = now
        w_pred = self.predict(now + self.lead); e_pred = -(w_pred - pan) / E_TO_DEG; e_deg = abs(w_pred - pan)
        if self.db > 0:
            if not self.hold and e_deg < self.db: self.hold = True
            elif self.hold and e_deg > 1.5 * self.db: self.hold = False
        if not self.hold:
            I_try = self.I + e_pred * DT
            if abs(self.kp * e_pred + self.ki * I_try) < LIMIT: self.I = I_try
            cmd = self.ff * w_pred + SIGN * (self.kp * e_pred + self.ki * self.I)
            if abs(cmd - self.prev_cmd) > 0.05: self.direction = math.copysign(1.0, cmd - self.prev_cmd)
            self.prev_cmd = cmd; self.theta_track = cmd + self.direction * self.bl / 2
        return self.theta_track


def episode(a):
    name, kind, seed, cfg = a
    cfg = dict(cfg); cal = cfg.pop("cal", 1.0); rig = g.make("G", kind, seed)
    c = OraclePred(rig.path, **cfg) if name == "T0" else PIPred(**cfg); c.reset(); theta, errs = 0.0, []
    for _ in range(1000):
        theta = limit(c.track(rig.read()), theta); rig.step(theta / cal); errs.append(rig.err())
    return rms(np.abs(np.array(errs[50:])))


def train():
    pool = Pool(8); seeds = range(400000, 400040)
    grid = {k: FINE[k] for k in ("kp", "ki", "lead", "ff", "bl")}
    obj = lambda cfg: float(np.mean(pool.map(episode, [("T0", k, s, cfg) for k in ("random", "sine0.25") for s in seeds])))
    cur = {k: TUNED[k] for k in grid}; cur.update(bl=0, cal=1.26); best = obj(cur)
    for sweep in range(2):
        for gk, vals in grid.items():
            for x in vals:
                if x == cur[gk]: continue
                tr = dict(cur, **{gk: x}); sc = obj(tr)
                if sc < best: best, cur = sc, tr
    json.dump({"T0": {"cfg": cur, "train_obj": best}}, open(os.path.join(HERE, "audit_r2_oracle_params.json"), "w"), indent=1); print("T0", best, cur)


def test():
    base = json.load(open(os.path.join(HERE, "audit_r2_g6_params.json")))["V_base"]["cfg"]; t0 = json.load(open(os.path.join(HERE, "audit_r2_oracle_params.json")))["T0"]["cfg"]
    pool = Pool(8); seeds = range(900000, 900200); os.makedirs(OUT, exist_ok=True); res = {}
    for kind in ("random", "sine0.25", "still"):
        a = np.array(pool.map(episode, [("A", kind, s, base) for s in seeds])); o = np.array(pool.map(episode, [("T0", kind, s, t0) for s in seeds]))
        d = o - a; rng = np.random.default_rng(0); bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]; res[kind] = (a, o)
        print(f"{kind:9s} base {a.mean():.3f} T0 {o.mean():.3f} diff {d.mean():+.3f} [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}] better {np.mean(d<0):.0%}", flush=True)
    np.savez(os.path.join(OUT, "test.npz"), **{f"{k}|{n}": v for k, (a, o) in res.items() for n, v in (("base", a), ("T0", o))})


if __name__ == "__main__":
    {"train": train, "test": test}[sys.argv[1]]()
