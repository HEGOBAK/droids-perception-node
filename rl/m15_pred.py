"""M15 gate 4b: realisable target-state predictors inside PI+PRED (docs/M15/GATE1_PREREG.md, Gate 4b).
Truth (rig.path) is used only (i) to generate labels offline and (ii) by sim.Rig to evaluate. No controller below reads it."""
import json, math, os
import numpy as np
from sim import DT, LIMIT, E_TO_DEG, limit, is_fresh, pred_active
import m15_gate1b as g
from baselines import PIPred, SIGN, rms

HERE = os.path.dirname(os.path.abspath(__file__))
g.PLANTS["G"] = dict(backlash=0.85, deadband=0.425, gain=1.26)
DTP = 0.005; TT = np.arange(0, 60.0 + DTP, DTP)


# ---------------- path families ----------------
def _scale(y):
    return 20.0 * y / max(np.abs(y).max(), 1e-9)


def fam_B(rng):                    # TRAIN: OU-velocity random walk (aperiodic, non-sinusoidal)
    tau, n = rng.uniform(0.7, 3.0), len(TT); v = np.zeros(n)
    for i in range(1, n): v[i] = v[i - 1] * (1 - DTP / tau) + rng.normal() * math.sqrt(DTP)
    return _scale(np.cumsum(v) * DTP)


def stop_go(rng, move, dwell):
    y, t, pos = np.zeros(len(TT)), 0.0, rng.uniform(-15, 15); out = []
    knots = [(0.0, pos)]
    while t < 61:
        t += rng.uniform(*dwell); knots.append((t, pos)); m = rng.uniform(*move); new = rng.uniform(-20, 20); t += m
        knots.append((t, new)); pos = new
    kt = np.array([k[0] for k in knots]); kp = np.array([k[1] for k in knots])
    y = np.empty(len(TT))
    for i, tq in enumerate(TT):                # cosine-eased moves, flat dwell
        j = max(0, min(np.searchsorted(kt, tq, side="right") - 1, len(kt) - 2)); a, b = kt[j], kt[j + 1]
        y[i] = kp[j] if kp[j] == kp[j + 1] else kp[j] + (kp[j + 1] - kp[j]) * 0.5 * (1 - math.cos(math.pi * min(max((tq - a) / (b - a), 0), 1)))
    return y


def fam_C(rng): return stop_go(rng, (0.5, 2.0), (0.5, 3.0))       # TRAIN
def fam_E(rng): return stop_go(rng, (0.25, 0.6), (0.5, 3.0))      # TEST: faster moves than any training move
def fam_D(rng):                                                   # TEST: chirp 0.1 -> 0.6 Hz over 20 s, then holds the last phase rate
    ph = rng.uniform(0, 2 * math.pi); f = np.clip(0.1 + 0.5 * TT / 20.0, 0.1, 0.6); return 20 * np.sin(2 * math.pi * np.cumsum(f) * DTP + ph)


FAM = {"B": fam_B, "C": fam_C, "D": fam_D, "E": fam_E}


def make_rig(kind, seed):
    """Plant G; path from a family letter or a sim kind. Same seed -> same plant, noise."""
    if kind in FAM:
        rig = g.make("G", "still", seed); rng = np.random.default_rng(seed + 31337); y = FAM[kind](rng)
        rig.path = (lambda yy: (lambda t: float(np.interp(t, TT, yy))))(y)
        return rig
    return g.make("G", kind, seed)


# ---------------- predictors ----------------
class ABG:
    """The shipped alpha-beta-gamma filter (copied from baselines.PIPred.track)."""
    def __init__(self, alpha=0.7, beta=0.5, gamma=0.1, **_): self.a, self.b, self.g = alpha, beta, gamma; self.reset()
    def reset(self): self.have = False; self.w = self.v = self.acc = 0.0; self.tw = 0.0
    def update(self, t, w, samples):
        if not self.have or t - self.tw > 0.5: self.w, self.v, self.acc, self.have = w, 0.0, 0.0, True
        else:
            dt = t - self.tw; tau = dt; pred = self.w + self.v * tau + 0.5 * self.acc * tau * tau; miss = w - pred
            self.w = pred + self.a * miss; self.v += self.acc * dt + self.b * miss / dt; self.acc += 2 * self.g * miss / (dt * dt)
        self.tw = t
    def predict(self, t, samples):
        tau = t - self.tw; return self.w + self.v * tau + 0.5 * self.acc * tau * tau


class Poly:
    """Weighted least-squares polynomial of the last N frames (forgetting factor per frame), evaluated at t."""
    def __init__(self, N=8, order=2, forget=0.9, **_): self.N, self.order, self.f = N, order, forget
    def reset(self): pass
    def update(self, t, w, samples): pass
    def predict(self, t, samples):
        s = samples[-self.N:]; n = len(s)
        if n == 1: return s[-1][1]
        o = min(self.order, n - 1); ts = np.array([x[0] for x in s]) - s[-1][0]; ws = np.array([x[1] for x in s])
        wt = self.f ** np.arange(n - 1, -1, -1); A = np.vander(ts, o + 1, increasing=True)
        try: c = np.linalg.lstsq(A * np.sqrt(wt)[:, None], ws * np.sqrt(wt), rcond=None)[0]
        except Exception: return s[-1][1]
        return float(sum(c[k] * (t - s[-1][0]) ** k for k in range(o + 1)))


K = 8
def feats(samples, now, lead, extra=None):
    """features for a learned predictor: last K frame samples relative to the latest one, and the horizon."""
    s = samples[-K:]; n = len(s); wl, tl = s[-1][1], s[-1][0]
    x = np.zeros(2 * (K - 1) + 1)
    for i in range(n - 1):          # i-th most recent before the last
        t_i, w_i = s[n - 2 - i]; x[2 * i] = w_i - wl; x[2 * i + 1] = t_i - tl
    # missing history is left zero (=same as last sample), flagged implicitly by dt = 0
    x[-1] = now + lead - tl
    return x if extra is None else np.concatenate([x, extra])


class Learned:
    """Linear (Ridge) or MLP predictor: output = w(now+lead) - w_last. Weights stored as numpy arrays (no sklearn at run time)."""
    def __init__(self, npz, **_):
        z = np.load(npz, allow_pickle=True); self.mu, self.sd = z["mu"], z["sd"]; self.Ws = [z[f"W{i}"] for i in range(int(z["n"]))]; self.bs = [z[f"b{i}"] for i in range(int(z["n"]))]
        self.ysd = float(z["ysd"]); self.lead = 0.0; self.imu = bool(z["imu"]) if "imu" in z.files else False
    def reset(self): pass
    def update(self, t, w, samples): pass
    def predict(self, t, samples):
        x = (feats(samples, 0.0, 0.0) * 0)  # placeholder (overwritten below)
        raise NotImplementedError
    def predict_at(self, now, lead, samples, extra=None):
        x = (feats(samples, now, lead, extra if self.imu else None) - self.mu) / self.sd
        for i, (W, b) in enumerate(zip(self.Ws, self.bs)):
            x = x @ W + b
            if i < len(self.Ws) - 1: x = np.maximum(x, 0)
        return samples[-1][1] + float(x[0]) * self.ysd


def imu_extra(c, now, pan, wl):
    """IMU-only inputs (Chu): how fast the turntable itself has been turning, and where the camera axis is relative to the last target estimate."""
    return np.array([pan - c.pan_at(now - 0.1), pan - c.pan_at(now - 0.3), pan - wl])


class PredCtl(PIPred):
    """PI on a predicted error with a pluggable predictor. Identical control part as baselines.PIPred."""
    def __init__(self, pred, learned=None, **kw):
        super().__init__(**kw); self.pr = pred; self.learned = learned

    def reset(self):
        super().reset(); self.samples = []
        if hasattr(self, "pr"): self.pr.reset()

    def track(self, s):
        now, (capture_s, valid, e), pan = s["now"], s["frame"], s["pan_meas"]
        self.history = [h for h in self.history if now - h[0] < 0.6] + [(now, pan)]
        if capture_s >= 0 and capture_s != self.last_capture and valid:
            self.last_valid_arrival = now
            t_exp = capture_s - self.L0
            w = self.pan_at(t_exp) - math.degrees(math.atan(e * math.tan(math.radians(E_TO_DEG))))
            if self.samples and t_exp - self.samples[-1][0] > 0.5: self.samples = []
            self.samples.append((t_exp, w)); self.samples = self.samples[-16:]; self.have = True; self.pr.update(t_exp, w, self.samples)
        self.last_capture = capture_s
        self.wp = None
        if pred_active(self, s):
            self.last_target = now
            w_pred = self.pr.predict_at(now, self.lead, self.samples, imu_extra(self, now, pan, self.samples[-1][1])) if isinstance(self.pr, Learned) else self.pr.predict(now + self.lead, self.samples)
            self.wp = w_pred; e_pred = -(w_pred - pan) / E_TO_DEG; e_deg = abs(w_pred - pan)
            if self.db > 0:
                if not self.hold and e_deg < self.db: self.hold = True
                elif self.hold and e_deg > 1.5 * self.db: self.hold = False
            else: self.hold = False
            if not self.hold:
                I_try = self.I + e_pred * DT
                if abs(self.kp * e_pred + self.ki * I_try) < LIMIT: self.I = I_try
                cmd = self.ff * w_pred + SIGN * (self.kp * e_pred + self.ki * self.I)
                if abs(cmd - self.prev_cmd) > 0.05: self.direction = math.copysign(1.0, cmd - self.prev_cmd)
                self.prev_cmd = cmd; self.theta_track = cmd + self.direction * self.bl / 2
        elif capture_s >= 0 and now - self.last_target > 2.0: self.I = 0.0
        return self.theta_track


def run(kind, seed, cfg, mk, collect=None):
    """One closed-loop 20 s episode. cfg: PIPred kwargs + cal; mk(cfg) -> predictor. Returns RMS error (deg)."""
    cfg = dict(cfg); cal = cfg.pop("cal", 1.0); rig = make_rig(kind, seed); pr = mk(cfg)
    kw = {k: cfg[k] for k in ("kp", "ki", "L0", "lead", "ff", "bl") if k in cfg}
    c = PredCtl(pr, **kw); c.reset(); theta, errs, ths, pans = 0.0, [], [], []
    for k in range(1000):
        s = rig.read(); theta = limit(c.track(s), theta); rig.step(theta / cal); errs.append(rig.err()); ths.append(theta); pans.append(rig.pan)
        if collect is not None and "pe" in collect and c.wp is not None and k > 60: collect["pe"].append(c.wp - rig.path(s["now"] + c.lead))
        if collect is not None and "X" in collect and k % 5 == 0 and len(c.samples) >= 3 and k > 60:
            lead = collect["rng"].uniform(0.0, 0.15); now = s["now"]
            collect["X"].append(feats(c.samples, now, lead, imu_extra(c, now, s["pan_meas"], c.samples[-1][1]) if collect.get("imu") else None)); collect["y"].append(rig.path(now + lead) - c.samples[-1][1])   # label = truth (offline only)
    if collect is not None and "sm" in collect:                      # smoothness of the servo command (gate 4b, registered before the test run)
        d = np.diff(np.array(ths[50:])); mv = d[np.abs(d) > 0.05]
        pn = np.array(pans[50:]); dp = np.diff(pn); mp = dp[np.abs(dp) > 0.01]; jk = np.diff(pn, 2)
        collect["sm"] = (float(np.mean(np.abs(d))), float(np.sum(np.diff(np.sign(mv)) != 0)) / 19.0, float(np.sqrt(np.mean(jk ** 2))), float(np.sum(np.diff(np.sign(mp)) != 0)) / 19.0)   # mean |d cmd| per tick (deg), reversals per second
    return rms(np.abs(np.array(errs[50:])))


MEMBERS = [(0.7, 0.3, 0.0), (0.7, 0.5, 0.1), (0.8, 0.8, 0.3), (0.9, 1.2, 0.6)]


class Bank:
    """Gate 5: bank of fixed alpha-beta-gamma filters, mixed by softmax(-lam * EMA of squared one-step innovation). Uses only frame data."""
    def __init__(self, lam=1.0, r=0.2, **_): self.lam, self.r = lam, r; self.reset()
    def reset(self): self.f = [ABG(*m) for m in MEMBERS]; self.ema = np.zeros(len(MEMBERS)); self.n = 0
    def update(self, t, w, samples):
        if self.n > 0 and all(f.have and t - f.tw <= 0.5 for f in self.f):
            miss = np.array([w - f.predict(t, samples) for f in self.f]); self.ema = (1 - self.r) * self.ema + self.r * miss ** 2 if self.n > 1 else miss ** 2
        for f in self.f: f.update(t, w, samples)
        self.n += 1
    def predict(self, t, samples):
        z = -self.lam * self.ema; z -= z.max(); wt = np.exp(z); wt /= wt.sum()
        return float(sum(w_ * f.predict(t, samples) for w_, f in zip(wt, self.f)))
