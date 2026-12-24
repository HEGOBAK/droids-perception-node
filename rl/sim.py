"""A small simulator of the Droids pan rig: SG90 servo + turntable + ESP32 camera + IMU.

Why a simulator? RL needs millions of practice ticks. The real rig does 50 ticks per second, so
1 million ticks would take 5.5 hours of real time. The simulator does it in a few minutes.

Signs (the same as the firmware): angles in degrees, + = LEFT (counter-clockwise seen from above).
  - target LEFT of the camera axis -> it appears at a small cx -> e < 0   (that is why SIGN = -1 in the PI)
  - ground-truth error = target bearing - true pan angle  (the number we want to make small)

One control tick (20 ms, 50 Hz) is:   sensors = rig.read()  ->  controller  ->  rig.step(theta)
Inside rig.step() the physics runs in 4 small sub-steps of 5 ms.

The flaw parameters (servo lag, backlash, camera delay, ...) are not known exactly. So every
episode picks NEW random values from a range ("domain randomization"). The policy then has to
work for the whole range, and hopefully also for the real rig, which is somewhere inside it.
The ranges come from measured.json (written by host/analyze_sysid.py after the M8 tests):
measured value +-30 %. Without measured.json the defaults below are used.
"""
import json
import math
import os

import numpy as np
import gymnasium as gym

DT = 0.02                   # control period (s) = 50 Hz
SUB = 4                     # physics sub-steps per tick (4 x 5 ms)
LIMIT = 20.0                # servo position limit (deg): the rig's firmware LIMIT_DEG (M11b: was 45, which hid the rig's pan overshoot to 22 deg = LIMP)
MAX_STEP = 3.0              # servo speed limit (deg per tick) = 150 deg/s
E_TO_DEG = 22.28            # e = 1 is 22.28 deg: half FOV measured on the rig (M8 scale test; M9 firmware HFOV). Used by the controllers.
HERE = os.path.dirname(os.path.abspath(__file__))
MEASURED = os.path.join(HERE, "measured.json")

# Default ranges (low, high) for each flaw parameter. Units in the comments.
DEFAULTS = {
    "tau": (0.04, 0.08),          # s     servo lag (first-order time constant)
    "vmax": (250, 500),           # deg/s servo top speed
    "deadband": (0.5, 1.5),       # deg   servo deadband, full width
    "backlash": (1.0, 3.0),       # deg   play between servo shaft and turntable, full width
    "gain": (1.0, 1.0),           # -     turntable degrees per commanded degree
    "disp": (0.0, 0.0),           # s     screen/compositor latency: the camera sees the target path of disp ago (M10: ~60 ms on the rig laptop)
    "imu_lag": (0.0, 0.0),        # s     the IMU pan the firmware reads is this old (M10: still-dot fit, effective L0 about -10 ms)
    "dead": (0.0, 0.0),           # s     pure dead time between a command and the servo reacting (M8 step test: 64-68 ms)
    "period": (0.128, 0.145),     # s     time between camera frames (M5: 135 ms)
    "proc": (0.045, 0.070),       # s     detection time = frame age when the result arrives (M5: 49-69 ms)
    "hidden": (0.04, 0.11),       # s     exposure -> capture_us: delay the firmware can not see (shortest)
    "hidden_jitter": (0.0, 0.04), # s     ... plus a random 0..hidden_jitter per frame (fb_count 1, GRAB_WHEN_EMPTY)
    "drop": (0.0, 0.03),          # -     probability that a frame has no valid target
    "noise_e": (0.0005, 0.006),   # e     centroid noise (M5 still target: most frames give the same e)
    "noise_v": (0.0, 0.0),  # e per deg/s  M11b: centroid noise grows with target speed (rig replay: innovation sd 0.78 deg on sine12 vs 0.41 in the sim; fitted 0.001)
    "rig_noise": (0.4, 1.0),      # -     M11b: scale of the recorded rig measurement-error sequences (0 = off)
    "hfov": (21.0, 24.0),         # deg   half field of view
    "boresight": (-1.0, 1.0),     # deg   camera axis vs IMU zero
    "imu_noise": (0.05, 0.05),    # deg   white noise on the IMU pan the controller reads (legacy 0.05; measured rig 0.0, see measured.json)
    "gyro_bias": (-0.1, 0.1),     # deg/s gyro bias left after the boot calibration
}
SPREAD = 0.30                     # measured value +-30 %
SPREAD_OF = {"hfov": 0.03, "period": 0.05, "dead": 1.0, "imu_lag": 0.5, "disp": 0.25}   # parameters M8 pinned down (hfov rms 0.005 e, frame 135.0 ms, dead 64/68 ms): narrower
FLOOR = {"boresight": 0.5, "gyro_bias": 0.05, "drop": 0.01, "noise_e": 0.0005, "gain": 0.0, "dead": 0.0, "imu_lag": 0.0, "disp": 0.0, "hidden_jitter": 0.01}  # smallest +- for these


def load_ranges(path=MEASURED):
    """Ranges for domain randomization: measured.json (+-30 %) where measured, defaults elsewhere."""
    ranges = dict(DEFAULTS)
    if not os.path.exists(path):
        return ranges
    params = json.load(open(path))["params"]
    for name in ranges:
        value = params.get(name, {}).get("value")
        if value is None:
            continue
        half = max(SPREAD_OF.get(name, SPREAD) * abs(value), FLOOR.get(name, 0.0))
        low = value - half
        if name not in ("boresight", "gyro_bias"):
            low = max(low, 0.0)                       # these can not be negative
        ranges[name] = (low, value + half)
    return ranges


TRAIN = load_ranges()
# Robustness test: clearly OUTSIDE the training ranges (slower, sloppier, later, noisier).
OOD = dict(TRAIN, tau=(0.10, 0.13), deadband=(2.0, 2.5), backlash=(3.5, 5.0),
           hidden=(0.13, 0.18), period=(0.16, 0.20), noise_e=(0.01, 0.02))
PATHS = ["still", "sine0.1", "sine0.25", "sine0.5", "random"]


def _wide():
    """M11b: much wider than the +-30 % of TRAIN, for a policy that must work on another placement (distance, tilt, play, delay, gain)."""
    w = {k: (max(0.0, (lo + hi) / 2 - 0.75 * (hi - lo)), (lo + hi) / 2 + 0.75 * (hi - lo)) for k, (lo, hi) in TRAIN.items()}
    w.update(tau=(0.004, 0.04), deadband=(0.5, 3.0), backlash=(0.5, 5.0), gain=(0.8, 1.4), disp=(0.0, 0.15), imu_lag=(0.0, 0.04),
             dead=(0.02, 0.10), hfov=(18.0, 28.0), boresight=(-4.0, 4.0), gyro_bias=(-0.15, 0.15))
    return w


WIDE = _wide()
TAIL_KEYS = ("disp", "backlash", "gain", "hfov", "boresight", "dead")   # parameters that change with placement / hardware
TAIL = 0.15


def n_tails(p, ranges):
    """How many of TAIL_KEYS sit in the outer 15 % at either end of their range."""
    n = 0
    for k in TAIL_KEYS:
        lo, hi = ranges[k]
        u = (p[k] - lo) / (hi - lo) if hi > lo else 0.5
        n += (u < TAIL) or (u > 1 - TAIL)
    return n


def sample_params(rng, ranges=None):
    """One random rig: a value for every flaw parameter.
    ranges may carry "_mode": "train" (fewer than 2 tail parameters) or "test" (at least 2): the held-out rigs of the generalization gate."""
    ranges = dict(ranges or TRAIN)
    mode = ranges.pop("_mode", None)
    lowplay = ranges.pop("_lowplay", False)          # M11b: half of the training rigs have little play / deadband (the replay gate failed there)
    while True:
        p = {name: rng.uniform(low, high) for name, (low, high) in ranges.items()}
        if lowplay and rng.random() < 0.5:
            p["backlash"], p["deadband"] = rng.uniform(0.5, 2.0), rng.uniform(0.5, 1.6)
        if mode is None or (mode == "train") == (n_tails(p, ranges) < 2):
            return p


def make_path(kind, rng):
    """The target bearing as a function of time: bearing(t) in degrees."""
    if kind == "train":                                       # the mixture used for training
        kind = rng.choice(["still", "sine", "random", "random"])
        if kind == "sine":
            f, amp, phase = rng.uniform(0.05, 0.6), rng.uniform(5, 22), rng.uniform(0, 2 * math.pi)
            return lambda t: amp * math.sin(2 * math.pi * f * t + phase)
    if kind == "still":
        c = rng.uniform(-10, 10)
        return lambda t: c
    if kind.startswith("sinez"):                              # "sinez0.25": dot still for 2 s (filter warm), then +-20 deg sine from phase 0 = full speed at once (the rig sine trial)
        f = float(kind[5:])
        return lambda t: 0.0 if t < 2.0 else 20 * math.sin(2 * math.pi * f * (t - 2.0))
    if kind.startswith("sine"):                               # "sine0.25" = +-20 deg at 0.25 Hz
        f, phase = float(kind[4:]), rng.uniform(0, 2 * math.pi)
        return lambda t: 20 * math.sin(2 * math.pi * f * t + phase)
    # smooth random: 4 sines (0.05-0.4 Hz) with random phases, scaled so the peak is +-20 deg
    fs, phases, amps = rng.uniform(0.05, 0.4, 4), rng.uniform(0, 2 * math.pi, 4), rng.uniform(0.5, 1, 4)
    ts = np.arange(0, 40, 0.05)
    peak = np.abs(sum(a * np.sin(2 * np.pi * f * ts + p) for a, f, p in zip(amps, fs, phases))).max()
    return lambda t: 20 / peak * sum(a * math.sin(2 * math.pi * f * t + p) for a, f, p in zip(amps, fs, phases))


PE_ALPHA = 0.064               # M11b gated assist: EMA of |pred_err| per 20 ms tick = time constant 0.3 s (a single noisy frame can not open the gate)
_RIG_LIB = None


class Rig:
    """The simulated hardware. It knows the truth (self.pan); controllers only get rig.read()."""

    def __init__(self, params, path, seed):
        self.p, self.path = params, path
        self.seed_noise = int(seed) + 13
        self.rng = np.random.default_rng(seed)        # noise (same seed -> same noise: paired runs)
        self.t = 0.0
        self.x = 0.0                                  # servo output shaft angle
        self.pan = 0.0                                # TRUE turntable angle (what the IMU measures)
        self.pan_prev = 0.0
        self.pan_hist = [0.0] * int(round(params.get("imu_lag", 0.0) / DT))   # true pan, one per tick, for the lagged IMU
        self.cmd_fifo = [0.0] * int(round(params.get("dead", 0.0) / (DT / SUB)))   # commands in flight (dead time), one per sub-step
        self.next_exposure = self.rng.uniform(0, params["period"])
        self.pending = []                             # frames still being processed: (ready_time, frame)
        self.frame = (-1.0, False, 0.0)               # latest result: (capture_s, valid, e); -1 = none yet

    def _rig_err(self):
        """Next recorded measurement error (deg): blocks of 20-60 frames from random recorded trials, random sign (own rng: the paired streams are untouched)."""
        global _RIG_LIB
        if _RIG_LIB is None:
            z = np.load(os.path.join(HERE, "rig_noise.npz")); _RIG_LIB = (z["err"], np.r_[0, np.cumsum(z["lens"])])
        if getattr(self, "_blk", None) is None or self._left == 0:
            if not hasattr(self, "_nrng"): self._nrng = np.random.default_rng(self.seed_noise)
            err, off = _RIG_LIB; k = int(self._nrng.integers(len(off) - 1)); n = int(self._nrng.integers(20, 61)); lo, hi = off[k], off[k + 1]
            st = int(self._nrng.integers(lo, max(lo + 1, hi - n))); self._blk = err[st:st + n]; self._left = len(self._blk); self._sign = 1.0 if self._nrng.random() < 0.5 else -1.0; self._pos = 0
        v = float(self._blk[self._pos]) * self._sign; self._pos += 1; self._left -= 1
        return v

    def bearing(self):
        return self.path(self.t)

    def err(self):
        """Ground-truth error (deg)."""
        return self.bearing() - self.pan

    def read(self):
        """What the ESP32 knows at the start of a tick: the latest camera result and the IMU."""
        while self.pending and self.pending[0][0] <= self.t:
            self.frame = self.pending.pop(0)[1]       # a frame finished processing
        p = self.p
        self.pan_hist.append(self.pan)
        pan_old = self.pan_hist.pop(0)                    # IMU lag (whole ticks): what the IMU says is the pan of imu_lag ago
        pan_meas = pan_old + p["gyro_bias"] * self.t + self.rng.normal(0, p.get("imu_noise", 0.05))   # AUDIT: imu_noise default 0.05 = legacy; rig IMU sample noise measured 0.000 deg (results/M15/gate2_replay.txt 2a), quantum 0.01
        pan_rate = (self.pan - self.pan_prev) / DT + self.rng.normal(0, 0.5)
        return {"now": self.t, "frame": self.frame, "pan_meas": pan_meas, "pan_rate": pan_rate}

    def step(self, theta_cmd):
        """Apply the servo command for one tick (20 ms)."""
        p, h = self.p, DT / SUB
        self.pan_prev = self.pan
        for _ in range(SUB):
            self.cmd_fifo.append(theta_cmd)                                   # dead time: the servo acts on an old command
            cmd = self.cmd_fifo.pop(0)
            # 1. SG90: drives towards the command, but only if the error is bigger than half the deadband
            error = p["gain"] * cmd - self.x
            drive = math.copysign(max(abs(error) - p["deadband"] / 2, 0.0), error)
            move = drive * (1 - math.exp(-h / p["tau"]))                    # first-order lag
            self.x += max(-p["vmax"] * h, min(p["vmax"] * h, move))         # top speed
            # 2. backlash: the turntable only moves when the shaft pushes on one side of the gap
            gap = p["backlash"] / 2
            self.pan = min(max(self.pan, self.x - gap), self.x + gap)
            self.t += h
            # 3. camera: take a picture every `period` seconds
            if self.t >= self.next_exposure:
                self.expose()
                self.next_exposure += p["period"] + self.rng.normal(0, 0.002)

    def expose(self):
        p = self.p
        rel = self.path(max(self.t - p.get("disp", 0.0), 0.0)) - self.pan - p["boresight"]                    # target angle seen by the camera
        u, n, j = self.rng.random(), self.rng.normal(0, 1.0), self.rng.random()   # always draw all (paired runs)
        if p.get("rig_noise", 0.0) > 0.0:                                   # M11b: recorded rig measurement error (rl/rig_noise.npz: high-passed w - screen bearing of PRED trials), block-bootstrapped
            n = -self._rig_err() * p["rig_noise"] / E_TO_DEG
        elif p.get("noise_v", 0.0) > 0.0:                                    # M11b: speed-dependent centroid noise (motion blur / rolling shutter): sd = noise_e + noise_v * |bearing rate|
            tt = max(self.t - p.get("disp", 0.0), 0.0); vel = abs(self.path(tt + 0.01) - self.path(max(tt - 0.01, 0.0))) / 0.02
            n *= p["noise_e"] + p["noise_v"] * vel
        else:
            n *= p["noise_e"]
        valid = abs(rel) < 0.97 * p["hfov"] and u > p["drop"]
        e = -math.tan(math.radians(rel)) / math.tan(math.radians(p["hfov"])) + n if valid else 0.0
        capture_s = self.t + p["hidden"] + j * p["hidden_jitter"]           # the time stamp the firmware writes
        ready = capture_s + p["proc"] + self.rng.uniform(-0.005, 0.005)     # result arrives after detection
        self.pending.append((ready, (capture_s, valid, e)))


def build_rig(kind, seed, ranges=None):
    """Same (kind, seed, ranges) -> same flaws, same path, same noise. Used for paired comparisons."""
    rng = np.random.default_rng(seed)
    return Rig(sample_params(rng, ranges), make_path(kind, rng), seed + 7919)


def limit(theta_want, last):
    """The firmware's output stage: position limit, then speed limit."""
    theta = max(-LIMIT, min(LIMIT, theta_want))
    return max(last - MAX_STEP, min(last + MAX_STEP, theta))


def is_fresh(s):
    """The firmware's observation_fresh: a valid target, less than 200 ms old."""
    capture_s, valid, _ = s["frame"]
    return capture_s >= 0 and valid and s["now"] - capture_s < 0.2


GATE = {"pred": os.environ.get("SIM_PRED_GATE", "fw")}   # AUDIT F1: "old" = PRED needs frame age < 0.2 s (legacy sim); "fw" = as control.c:237 (PRED runs while a valid frame arrived < 0.5 s ago)


def pred_active(c, s):
    """Whether a PIPred-type controller c should act this tick."""
    if GATE["pred"] == "old":
        return is_fresh(s) and c.have
    return c.have and s["now"] - c.last_valid_arrival < 0.5


class ResidualEnv(gym.Env):
    """The RL task. Every tick:  theta = limit(base controller + residual),
    residual = res_max * clip(action, -1, 1).

    Observation (the SAME order and meaning as the firmware, m11/policy.h):
      0 e               e of the latest frame (0 if that frame had no valid target)
      1 e_prev          e of the frame before it (changes only when a new frame arrives)
      2 frame_age_s     now - capture of the latest frame, capped at 0.5 s (0.5 if none yet)
      3 pan_deg         IMU pan angle
      4 theta_prev_deg  last servo command
      5 I               the base controller's integral, BEFORE this tick's update
      6 pan_rate_dps    IMU pan rate
      7 target_valid    1 = latest frame valid and younger than 0.2 s
    extra=True adds 3 inputs from a predictor (PIPred.features in baselines.py):
      8 pred_err_deg    predicted target bearing now - pan now
      9 target_speed_dps
     10 est_age_s       time since the predictor's last estimate, capped at 0.5 s
    The training code (VecNormalize) scales the inputs and clips them to +-10, like policy.c.
    """
    EP_LEN = 1000                 # ticks per episode = 20 s
    RATE_PENALTY = 0.05           # reward cost per degree of change of the residual

    def __init__(self, base="pi", res_max=20.0, extra=True, pred="pred_params.json", ranges=None, path_kind="train",
                 rate_max=None, rate_penalty=None, hist=0, res_penalty=0.0, still_gate=None, guard=False, err_gate=None, reward="l1", cal=1.0):
        from baselines import PI, PIPred, load_pred
        params = load_pred(pred)                             # predictor parameters (B and the extra inputs)
        self.base = PI() if base == "pi" else PIPred(**params)
        self.predictor = PIPred(**params)                    # its own copy, only for the extra inputs
        self.res_max, self.extra, self.ranges, self.path_kind = res_max, extra, ranges, path_kind
        self.rate_max = rate_max            # M11b: max change of the applied residual per tick (deg); None = unbounded (M10)
        self.rate_penalty = self.RATE_PENALTY if rate_penalty is None else rate_penalty
        self.res_penalty = res_penalty        # M11b: reward cost per degree of |residual| (stay at 0 when it does not help)
        self.still_gate = still_gate          # M11b: residual is scaled by clip((|target speed est| - g) / 2g, 0, 1): no push on a still target
        self.err_gate = tuple(err_gate) if err_gate else None   # M11b gated assist: residual x clip((|pred_err| - lo) / (hi - lo), 0, 1): RL only acts when the PI+PRED error is already large
        self.guard = guard                    # M11b: residual that pushes OUTWARD is faded to 0 between |pan| 17 and 19 deg (firmware does the same)
        self.cal = cal                        # R10: command / cal at the servo stage (rig gain compensation, as gate-9..11 firmware FILT 3); 1.0 = legacy
        self.reward_mode = reward             # AUDIT F8: "l1" = -|err| (legacy), "sq" = -err^2 (matches the RMS metric)
        self.hist = hist                      # M11b: past ticks of [pan, theta_prev, residual_prev, pred_err] in the observation (implicit system ID)
        n_obs = (11 if extra else 8) + 4 * hist
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (n_obs,), np.float32)
        self.action_space = gym.spaces.Box(-1.0, 1.0, (1,), np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        o = options or {}                                    # evaluate.py passes kind/seed for pairing
        seed = o.get("seed", int(self.np_random.integers(1 << 30)))
        self.rig = build_rig(o.get("kind", self.path_kind), seed, o.get("ranges", self.ranges))
        self.base.reset()
        self.predictor.reset()
        self.theta, self.residual, self.k = 0.0, 0.0, 0
        self.e_prev, self.e_now, self.last_capture = 0.0, 0.0, -1.0
        self.h = [[0.0] * 4 for _ in range(self.hist)]
        self.s_speed = 0.0; self.s_pe = 0.0; self.pe_f = 0.0
        return self.observe(self.rig.read()), {}

    def observe(self, s):
        """Build the observation from the sensors (the base controller has NOT run yet this tick)."""
        self.s = s
        capture_s, valid, e = s["frame"]
        if capture_s >= 0 and capture_s != self.last_capture:      # a new frame: remember the previous e
            self.e_prev, self.e_now, self.last_capture = self.e_now, e, capture_s
        age = min(s["now"] - capture_s, 0.5) if capture_s >= 0 else 0.5
        obs = [e, self.e_prev, age, s["pan_meas"], self.theta, self.base.I, s["pan_rate"],
               float(valid and age < 0.2)]
        if self.extra:
            self.predictor.track(s)                          # update its estimate with this tick's data
            obs += self.predictor.features(s["now"], s["pan_meas"])
            self.s_speed = obs[9]; self.s_pe = obs[8]; self.pe_f += PE_ALPHA * (abs(obs[8]) - self.pe_f)   # persistent error: 0.3 s EMA of |pred_err|
        if self.hist:
            for row in self.h:
                obs += row
            self.h = self.h[1:] + [[s["pan_meas"], self.theta, self.residual, obs[8] if self.extra else 0.0]]
        return np.array(obs, np.float32)

    def step(self, action):
        residual = self.res_max * float(np.clip(action[0], -1, 1))
        if self.still_gate:
            residual *= float(np.clip((abs(self.s_speed) - self.still_gate) / (2.0 * self.still_gate), 0.0, 1.0))   # 0 below g deg/s, full at 3g
        if self.err_gate:
            lo, hi = self.err_gate
            residual *= float(np.clip((self.pe_f - lo) / (hi - lo), 0.0, 1.0))
        if self.guard and residual * self.s["pan_meas"] > 0:
            residual *= float(np.clip((19.0 - abs(self.s["pan_meas"])) / 2.0, 0.0, 1.0))
        if self.rate_max is not None:
            residual = float(np.clip(residual, self.residual - self.rate_max, self.residual + self.rate_max))
        track = self.base.track(self.s)                      # base controller (updates its integral)
        self.theta = limit(track + residual, self.theta)
        self.rig.step(self.theta / self.cal)
        err = self.rig.err()
        reward = (-err * err if self.reward_mode == "sq" else -abs(err)) - self.rate_penalty * abs(residual - self.residual) - self.res_penalty * abs(residual)
        self.residual, self.k = residual, self.k + 1
        return self.observe(self.rig.read()), reward, False, self.k >= self.EP_LEN, {"err": err}
