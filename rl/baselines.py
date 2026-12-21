"""The classical controllers: A = the M5 PI, B = PI + predictor. Plus a runner and a tuner.

PI      the control.c logic (KP 15, KI 120 = rig gains since M7; SIGN -1, anti-windup, hold when stale,
        integral reset after 2 s without target).
PIPred  the same PI, but it is given a PREDICTED error instead of the old camera error:
        1. where was the target (in the world) when the picture was taken?
              w = pan_IMU(capture time - L0) + angle of the target in the picture
        2. an alpha-beta-gamma filter on w gives the target position, speed and acceleration
        3. predict where the target is NOW (+ lead), subtract the pan NOW -> predicted error
        4. optional: feed-forward of the predicted bearing (ff) and a backlash push (bl)
        The IMU updates every tick, so the predicted error is fresh every tick (not every 135 ms).

    python3 baselines.py            quick check (RMS error per path for A and B)
    python3 baselines.py tune       re-tune PIPred on the current sim (M10, after system ID) -> pred_params.json

pred_params.json is THE predictor file: M9 runs it on the ESP32 (controller B), the RL policy's 3 extra
inputs are computed with it, and export_policy.py stores it inside policy.npz. After re-tuning it,
re-train the policy (its extra inputs changed).
"""
import itertools
import json
import math
import os
import sys
import time

import numpy as np
from sim import DT, LIMIT, E_TO_DEG, PATHS, build_rig, limit, is_fresh, pred_active

KP, KI, SIGN = 8.0, 120.0, -1.0       # M10: the rig PI (firmware m9/control.c KP_DEFAULT 8, KI 120); 15/120 limit-cycled on a still dot
LOST_S = 2.0                       # reset the integral after this long without a target
HERE = os.path.dirname(os.path.abspath(__file__))
TUNED_FILE = os.path.join(HERE, "pred_params.json")


def load_pred(name="pred_params.json"):
    """PIPred parameters from a json file next to this script ({} = the defaults in PIPred)."""
    path = os.path.join(HERE, name)
    return json.load(open(path))["pipred"] if os.path.exists(path) else {}


TUNED = load_pred()


class PI:
    """Controller A: the M5 PI."""

    def __init__(self, kp=KP, ki=KI):
        self.kp, self.ki = kp, ki
        self.reset()

    def reset(self):
        self.I = 0.0                 # integral of e
        self.theta_track = 0.0       # last command (kept while there is no fresh target)
        self.last_target = 0.0       # time the target was last seen

    def track(self, s):
        now, (capture_s, valid, e) = s["now"], s["frame"]
        if is_fresh(s):
            self.last_target = now
            I_try = self.I + e * DT
            if abs(self.kp * e + self.ki * I_try) < LIMIT:      # anti-windup: only integrate if not saturated
                self.I = I_try
            self.theta_track = SIGN * (self.kp * e + self.ki * self.I)
        elif capture_s >= 0 and now - self.last_target > LOST_S:
            self.I = 0.0
        return self.theta_track


class PIPred(PI):
    """Controller B: the PI on a predicted error. Parameters: see the module docstring."""

    def __init__(self, kp=KP, ki=KI, L0=0.075, alpha=0.85, beta=0.7, gamma=0.2, lead=0.05, ff=0.25, bl=2.0, db=0.5):
        self.db = db                 # M11b: error deadband (deg) with 1.5x hysteresis, as in firmware (DB 0.5 on the rig): command and integrator frozen inside
        self.L0, self.alpha, self.beta, self.gamma = L0, alpha, beta, gamma
        self.lead, self.ff, self.bl = lead, ff, bl
        super().__init__(kp, ki)

    def reset(self):
        super().reset()
        self.history = []            # (time, pan) of the last 0.6 s: a ring buffer of 30 entries on the ESP32
        self.last_capture = -1.0
        self.have = False            # do we have an estimate yet?
        self.last_valid_arrival = -1e9
        self.w = self.v = self.acc = 0.0     # target bearing (deg), speed (deg/s), acceleration (deg/s^2)
        self.tw = 0.0                # the time the estimate belongs to
        self.direction, self.prev_cmd = 0.0, 0.0
        self.hold = False
        self.misses = []             # (frame interval, innovation) for diagnostics

    def pan_at(self, t):
        """IMU pan at time t (straight-line interpolation in the history)."""
        h = self.history
        if t <= h[0][0]:
            return h[0][1]
        for (t0, p0), (t1, p1) in zip(h, h[1:]):
            if t0 <= t <= t1:
                return p0 + (p1 - p0) * (t - t0) / (t1 - t0)
        return h[-1][1]

    def predict(self, t):
        tau = t - self.tw
        return self.w + self.v * tau + 0.5 * self.acc * tau * tau

    def track(self, s):
        now, (capture_s, valid, e), pan = s["now"], s["frame"], s["pan_meas"]
        self.history = [h for h in self.history if now - h[0] < 0.6] + [(now, pan)]
        if capture_s >= 0 and capture_s != self.last_capture and valid:
            self.last_valid_arrival = now      # a new valid frame
            t_exp = capture_s - self.L0                                       # estimated exposure time
            w = self.pan_at(t_exp) - math.degrees(math.atan(e * math.tan(math.radians(E_TO_DEG))))
            if not self.have or t_exp - self.tw > 0.5:                        # first frame (or after a gap)
                self.w, self.v, self.acc, self.have = w, 0.0, 0.0, True
            else:
                dt = t_exp - self.tw
                miss = w - self.predict(t_exp)                                # measurement - prediction
                self.misses.append((t_exp - self.tw, miss))
                self.w = self.predict(t_exp) + self.alpha * miss
                self.v += self.acc * dt + self.beta * miss / dt
                self.acc += 2 * self.gamma * miss / (dt * dt)
            self.tw = t_exp
        self.last_capture = capture_s
        if pred_active(self, s):
            self.last_target = now
            w_pred = self.predict(now + self.lead)
            e_pred = -(w_pred - pan) / E_TO_DEG                               # predicted error in e units
            e_deg = abs(w_pred - pan)
            if self.db > 0:
                if not self.hold and e_deg < self.db: self.hold = True
                elif self.hold and e_deg > 1.5 * self.db: self.hold = False
            else:
                self.hold = False
            if not self.hold:
                I_try = self.I + e_pred * DT
                if abs(self.kp * e_pred + self.ki * I_try) < LIMIT:
                    self.I = I_try
                cmd = self.ff * w_pred + SIGN * (self.kp * e_pred + self.ki * self.I)
                if abs(cmd - self.prev_cmd) > 0.05:                           # which way are we moving?
                    self.direction = math.copysign(1.0, cmd - self.prev_cmd)
                self.prev_cmd = cmd
                self.theta_track = cmd + self.direction * self.bl / 2         # push to the far side of the gap
        elif capture_s >= 0 and now - self.last_target > LOST_S:
            self.I = 0.0
        return self.theta_track

    def features(self, now, pan):
        """The 3 extra RL inputs (m9/pipred.c pipred_features computes exactly these):
        predicted bearing now - pan (deg), target speed (deg/s), time since the estimate (s, max 0.5)."""
        since = now - self.tw
        return [self.w + self.v * since - pan, self.v, min(since, 0.5)]


def run_episode(ctrl, kind, seed, ranges=None, ticks=1000, skip=50, trace=False):
    """One 20 s episode. Returns |error| per tick after the first second (and the trace if asked)."""
    rig, theta, errors, rows = build_rig(kind, seed, ranges), 0.0, [], []
    ctrl.reset()
    for _ in range(ticks):
        theta = limit(ctrl.track(rig.read()), theta)
        rig.step(theta)
        errors.append(rig.err())
        if trace:
            rows.append((rig.t, rig.bearing(), rig.pan, theta))
    errors = np.abs(np.array(errors[skip:]))
    return (errors, np.array(rows)) if trace else errors


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def onset_peak(cfg, seeds, kind="sinez0.25", ticks=300):
    """Highest turntable angle (deg) in the first 4 s of the +-20 deg sine that starts at full speed (M10 T7: the rig tripped LIMP at 22 deg)."""
    out = []
    for s in seeds:
        _, rows = run_episode(PIPred(**cfg), kind, s, ticks=ticks, trace=True)
        out.append(rows[:, 2].max())
    return np.array(out)


def score(cfg, seeds=range(100000, 100030)):
    """Tuning objective: average over the 5 path types of the mean RMS error."""
    r = np.array([[rms(run_episode(PIPred(**cfg), k, s)) for s in seeds] for k in PATHS])     # (path, seed)
    worst = np.sort(r.ravel())[-max(1, r.size // 10):]                    # M10: also punish the worst 10 % of rigs (stability margin)
    return float(r.mean() + 0.5 * worst.mean())


def tune():
    """Random search, then coordinate descent from the 4 best. About 10-20 min on 4 cores."""
    from multiprocessing import Pool
    grid = dict(kp=[2, 3.5, 5, 10, 20, 30, 40, 60], ki=[10, 20, 40, 80, 120], L0=[-0.03, 0.0, 0.03, 0.05, 0.075, 0.1, 0.13],
                alpha=[0.3, 0.5, 0.7, 0.85, 1.0], beta=[0.1, 0.2, 0.35, 0.5, 0.7, 0.9, 1.1, 1.4],
                gamma=[0.0, 0.02, 0.05, 0.1, 0.2, 0.3], lead=[0, 0.025, 0.05, 0.075, 0.1, 0.15, 0.2],
                ff=[0.0, 0.25, 0.5, 0.75, 1.0], bl=[0, 0.5, 1, 2, 3])
    from sim import MEASURED
    if os.path.exists(MEASURED):                     # centre the L0 grid on the measured mean hidden delay
        L0 = json.load(open(MEASURED)).get("extra", {}).get("L0_recommended")
        if L0:
            grid["L0"] = [round(L0 + d, 3) for d in (-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.04) if L0 + d >= -0.05]
    rng, t0 = np.random.default_rng(0), time.time()
    with Pool() as pool:
        candidates = [{k: v[rng.integers(len(v))] for k, v in grid.items()} for _ in range(800)]
        quick = pool.starmap(score, [(c, range(110000, 110010)) for c in candidates])
        best, best_score = None, 1e9
        for start in [candidates[i] for i in np.argsort(quick)[:4]]:
            cur, cur_score = start, score(start)
            for _ in range(2):
                for name, values in grid.items():
                    cfgs = [dict(cur, **{name: v}) for v in values]
                    scores = pool.map(score, cfgs)
                    i = int(np.argmin(scores))
                    if scores[i] < cur_score:
                        cur, cur_score = cfgs[i], scores[i]
            print(f"start -> {cur}  score {cur_score:.3f}", flush=True)
            if cur_score < best_score:
                best, best_score = cur, cur_score
    json.dump({"pipred": best, "score": best_score, "minutes": (time.time() - t0) / 60}, open(TUNED_FILE, "w"), indent=1)
    print("saved", TUNED_FILE, best, f"{best_score:.3f}")


if __name__ == "__main__":
    if sys.argv[1:] == ["tune"]:
        tune()
    else:
        for name, ctrl in [("A  PI (M5)", PI()), ("B  PI+pred", PIPred(**TUNED))]:
            print(name, " ".join(f"{k} {rms(run_episode(ctrl, k, 1)):.2f}" for k in PATHS))
