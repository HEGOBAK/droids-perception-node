"""M14 gate 2a: sim kill-gate. PI+PRED with a per-frame velocity measurement from the measured blur sensor (docs/M14/GATE2A_PREREG.md).

    python m14_gate2a.py train      choose kappa per variant on TRAIN seeds -> m14_r3_kappa.json
    python m14_gate2a.py test [sensor.npz]   one-shot test on TEST seeds with the frozen kappa -> results/M14/gate2a/
"""
import json, math, os, sys
from multiprocessing import Pool
import numpy as np
import sim
from sim import DT, E_TO_DEG, Rig, build_rig, limit, is_fresh, sample_params, make_path, pred_active
from baselines import PIPred, TUNED, rms

HERE = os.path.dirname(os.path.abspath(__file__))
sim.GATE['pred'] = 'fw'; sim.TRAIN['rig_noise'] = (0.2, 0.2)   # AUDIT R1/R1b best-fit sim
BINS = np.array([0, 10, 20, 40, 60, 90, 130], float)


class Sensor:
    """Empirical blur sensor (rows recorded in gate 1): returns (|v|_hat, sign_ok) for a true |v|."""
    def __init__(self, path, rng):
        z = np.load(path); self.rng = rng
        self.err = {b: (z["vhat"] - z["v"])[z["speed"] == b] for b in BINS}
        self.ok = {b: z["sign_ok"][z["speed"] == b] for b in BINS}

    def sample(self, v):
        v = abs(v)
        if v >= BINS[-1]:
            b = BINS[-1]
        else:
            i = int(np.searchsorted(BINS, v, side="right") - 1); lo, hi = BINS[i], BINS[i + 1]
            b = hi if self.rng.random() < (v - lo) / (hi - lo) else lo
        k = int(self.rng.integers(len(self.err[b])))
        vhat = max(0.0, v + float(self.err[b][k]))
        ok = bool(self.ok[b][k]) if b > 0 else bool(self.rng.random() < 0.5)
        return vhat, ok


class VRig(Rig):
    def __init__(self, params, path, seed, sensor_path):
        super().__init__(params, path, seed)
        self.sensor = Sensor(sensor_path, np.random.default_rng(seed + 77))     # own stream: paired draws of the base sim are untouched
        self.vm = {}

    def expose(self):
        p = self.p
        tt = max(self.t - p.get("disp", 0.0), 0.0)
        dpath = (self.path(tt + 0.01) - self.path(max(tt - 0.01, 0.0))) / 0.02
        pan_rate = (self.pan - self.pan_prev) / DT
        v_rel = dpath - pan_rate
        super().expose()
        cap = self.pending[-1][1][0]
        vhat, ok = self.sensor.sample(v_rel)
        self.vm[cap] = dict(v_world=dpath, v_true=v_rel, vhat=vhat, sign=(1.0 if v_rel >= 0 else -1.0) * (1.0 if ok else -1.0))

    def read(self):
        s = super().read()
        s["vm"] = self.vm.get(self.frame[0])
        return s


class VPred(PIPred):
    def __init__(self, mode=None, kappa=0.5, **kw):
        self.mode, self.kappa = mode, kappa
        super().__init__(**kw)

    def track(self, s):
        # identical to PIPred.track, plus the velocity update before self.tw = t_exp
        import baselines as B
        now, (capture_s, valid, e), pan = s["now"], s["frame"], s["pan_meas"]
        self.history = [h for h in self.history if now - h[0] < 0.6] + [(now, pan)]
        if capture_s >= 0 and capture_s != self.last_capture and valid:
            self.last_valid_arrival = now
            t_exp = capture_s - self.L0
            w = self.pan_at(t_exp) - math.degrees(math.atan(e * math.tan(math.radians(E_TO_DEG))))
            first = (not self.have) or (t_exp - self.tw > 0.5)
            if first:
                self.w, self.v, self.acc, self.have = w, 0.0, 0.0, True
            else:
                dt = t_exp - self.tw
                miss = w - self.predict(t_exp)
                self.w = self.predict(t_exp) + self.alpha * miss
                self.v += self.acc * dt + self.beta * miss / dt
                self.acc += 2 * self.gamma * miss / (dt * dt)
            vm = s.get("vm")
            if self.mode and vm is not None:
                pr = (self.pan_at(t_exp + 0.03) - self.pan_at(t_exp - 0.03)) / 0.06
                if self.mode == "O2":
                    self.v += (1.0 if first else self.kappa) * (vm["v_world"] - self.v); v_rel = None
                elif self.mode == "O":
                    v_rel = vm["v_true"]
                elif self.mode == "B1":
                    s_pred = 1.0 if (self.v - pr) >= 0 else -1.0
                    v_rel = s_pred * vm["vhat"]
                else:                                                    # B2
                    v_rel = vm["sign"] * vm["vhat"]
                k = 1.0 if first else self.kappa
                if v_rel is not None: self.v += k * ((v_rel + pr) - self.v)
            self.tw = t_exp
        self.last_capture = capture_s
        if pred_active(self, s):                                    # unchanged tail of PIPred.track
            self.last_target = now
            w_pred = self.predict(now + self.lead)
            e_pred = -(w_pred - pan) / E_TO_DEG
            e_deg = abs(w_pred - pan)
            if self.db > 0:
                if not self.hold and e_deg < self.db: self.hold = True
                elif self.hold and e_deg > 1.5 * self.db: self.hold = False
            else:
                self.hold = False
            if not self.hold:
                I_try = self.I + e_pred * DT
                if abs(self.kp * e_pred + self.ki * I_try) < B.LIMIT:
                    self.I = I_try
                cmd = self.ff * w_pred + B.SIGN * (self.kp * e_pred + self.ki * self.I)
                if abs(cmd - self.prev_cmd) > 0.05:
                    self.direction = math.copysign(1.0, cmd - self.prev_cmd)
                self.prev_cmd = cmd
                self.theta_track = cmd + self.direction * self.bl / 2
        elif capture_s >= 0 and now - self.last_target > B.LOST_S:
            self.I = 0.0
        return self.theta_track


def episode(args):
    mode, kappa, kind, seed, sensor_path = args
    rng = np.random.default_rng(seed)
    rig = VRig(sample_params(rng, None), make_path(kind, rng), seed + 7919, sensor_path)
    ctrl = VPred(mode=mode, kappa=kappa, **TUNED); ctrl.reset()
    theta, errs, ths = 0.0, [], []
    for _ in range(1000):
        theta = limit(ctrl.track(rig.read()), theta); rig.step(theta); errs.append(rig.err()); ths.append(theta)
    return rms(np.abs(np.array(errs[50:]))), float(np.mean(np.abs(np.diff(ths[50:]))))


PATHS3 = ["sine0.25", "sine0.5", "random"]
KAPPAS = [0.1, 0.2, 0.4, 0.6, 0.8, 1.0]
S1 = os.path.join(HERE, "blur_sensor_run1.npz")


def main():
    mode = sys.argv[1]
    pool = Pool(8)
    if mode == "train":
        seeds = range(100100, 100140); best = {}
        for var in ("B1", "B2", "O", "O2"):
            sc = []
            for k in KAPPAS:
                r = pool.map(episode, [(var, k, p, s, S1) for p in PATHS3 for s in seeds])
                sc.append(float(np.sum(np.array(r)[:, 0]))); print(var, k, round(sc[-1], 2), flush=True)
            best[var] = KAPPAS[int(np.argmin(sc))]
        a = pool.map(episode, [(None, 0, p, s, S1) for p in PATHS3 for s in seeds]); print("A train sum", round(float(np.sum(np.array(a)[:, 0])), 2))
        json.dump(best, open(os.path.join(HERE, "m14_r3_kappa.json"), "w")); print("kappa", best)
    else:
        sensor = sys.argv[2] if len(sys.argv) > 2 else S1
        kap = json.load(open(os.path.join(HERE, "m14_r3_kappa.json")))
        seeds = list(range(200000, 200200)); out = {}
        for kind in PATHS3 + ["still"]:
            res = {"A": np.array(pool.map(episode, [(None, 0, kind, s, sensor) for s in seeds]))}   # (n,2): rms, activity
            for var in ("B1", "B2", "O", "O2"):
                res[var] = np.array(pool.map(episode, [(var, kap[var], kind, s, sensor) for s in seeds]))
            out[kind] = res
            for var in ("B1", "B2", "O", "O2"):
                dA = res[var][:, 1] - res['A'][:, 1]; d = res[var][:, 0] - res['A'][:, 0]; rng = np.random.default_rng(1)
                bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
                print(f"{kind:9s} {var}: A {res['A'][:,0].mean():.3f}  {var} {res[var][:,0].mean():.3f}  act diff {dA.mean():+.4f}  rms diff {d.mean():+.3f} [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]  better in {np.mean(d < 0):.0%} of seeds", flush=True)
        os.makedirs(os.path.join(HERE, "..", "results", "AUDIT", "r3"), exist_ok=True)
        np.savez(os.path.join(HERE, "..", "results", "AUDIT", "r3", "test_" + os.path.basename(sensor).replace(".npz", "") + ".npz"), **{f"{k}_{v}": a for k, r in out.items() for v, a in r.items()}, kappa=json.dumps(kap))


if __name__ == "__main__":
    main()
