"""Target paths and screen geometry for target_screen.py (no pygame in here, so tests can import it).

Geometry, seen from above:

        screen  ──────────●──────────── x_px (draw units)
                 ← left   |   right →
                          | D_mm (pan AXIS → screen glass)
                          |
                        camera (on the servo, looking at the screen)

A dot at bearing b (degrees) sits  D_mm * tan(b)  millimetres from the point straight ahead.
SIGN CONVENTION: + bearing = LEFT, the same as the servo (+ angle = CCW seen from above).
The camera looks the same way you do when you sit at the laptop, so "left" for the camera
is the left of the screen = smaller x_px. That is why bearing_to_x has a minus sign.
If your log shows pan and bearing with opposite signs, use --bearing-sign -1 (or fix the firmware).

Why measure D from the pan AXIS and not from the lens: the lens is in front of the servo shaft
and turns with it, so "dot centred in the image" means "the dot is on the line from the shaft
through the lens". That line's angle is the bearing seen from the shaft.
"""
import json
import math
import os

import numpy as np

CAL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screen_cal.json")
EDGE_MARGIN_PX = 4          # keep the whole dot this far from the screen edge


# ---------------------------------------------------------------- calibration file

def default_calibration():
    """Values used before Chu has calibrated (px_per_mm is only a guess!)."""
    return {"px_per_mm": 5.0,       # draw units per millimetre on the glass (MEASURE IT)
            "dot_y": None,          # screen row of the dot centre (None = middle of the screen)
            "center_offset_px": 0,  # shift of the 0° point from the screen centre (+ = right)
            "screen_size": None,    # (w, h) in draw units when it was saved, as a sanity check
            "measured": False}      # becomes True once calibration mode saved it


def load_calibration(path=CAL_PATH):
    cal = default_calibration()
    if os.path.exists(path):
        with open(path) as f:
            cal.update(json.load(f))
    return cal


def save_calibration(cal, path=CAL_PATH):
    with open(path, "w") as f:
        json.dump(cal, f, indent=2)
    return path


# ---------------------------------------------------------------- geometry

class Geometry:
    """Converts a bearing (degrees) into a screen x position (draw units) and back."""

    def __init__(self, screen_w, px_per_mm, distance_mm, center_offset_px=0,
                 dot_diameter_mm=30.0, bearing_sign=+1):
        self.screen_w = screen_w
        self.px_per_mm = px_per_mm
        self.distance_mm = distance_mm
        self.cx = screen_w / 2 + center_offset_px
        self.radius_px = dot_diameter_mm / 2 * px_per_mm
        self.sign = bearing_sign

    def bearing_to_x(self, bearing_deg):
        """x_px = cx - sign * px_per_mm * D_mm * tan(bearing)   (minus: + bearing = left)."""
        b = np.radians(bearing_deg)
        return self.cx - self.sign * self.px_per_mm * self.distance_mm * np.tan(b)

    def x_to_bearing(self, x_px):
        mm = (self.cx - x_px) / self.px_per_mm * self.sign
        return np.degrees(np.arctan2(mm, self.distance_mm))

    def max_bearing(self):
        """Largest |bearing| (deg) for which the whole dot is still on the screen, both sides."""
        room_px = min(self.cx, self.screen_w - self.cx) - self.radius_px - EDGE_MARGIN_PX
        if room_px <= 0:
            return 0.0
        return math.degrees(math.atan(room_px / (self.px_per_mm * self.distance_mm)))


# ---------------------------------------------------------------- paths
# Every path is an object with  .bearing(t)  (t = seconds since the trial started, may be an array)
# and  .params  (a dict that goes into the log header so a trial can be reproduced).

class StillPath:
    def __init__(self, bearing):
        self.params = {"path": "still", "bearing": bearing}

    def bearing(self, t):
        return np.zeros_like(np.asarray(t, dtype=float)) + self.params["bearing"]


class SinePath:
    """center + amp * sin(2 pi f t). Peak rate = amp * 2 pi f  (deg/s)."""

    def __init__(self, amp, freq, center=0.0):
        self.params = {"path": "sine", "amp": amp, "freq": freq, "center": center,
                       "peak_rate": amp * 2 * math.pi * freq}

    def bearing(self, t):
        p = self.params
        return p["center"] + p["amp"] * np.sin(2 * math.pi * p["freq"] * np.asarray(t, dtype=float))


class TrianglePath:
    """center + amp * tri(2 pi f t), tri = (2/pi) * asin(sin(.)): constant |rate| = 4 amp f, rate flips instantly at the corners (gate 10, out-of-family)."""

    def __init__(self, amp, freq, center=0.0):
        self.params = {"path": "triangle", "amp": amp, "freq": freq, "center": center, "peak_rate": 4 * amp * freq}

    def bearing(self, t):
        p = self.params
        return p["center"] + p["amp"] * (2 / math.pi) * np.arcsin(np.sin(2 * math.pi * p["freq"] * np.asarray(t, dtype=float)))


class HoldMovePath:
    """Gate 10, out-of-family: hold a level for U(hold) s, then smoothstep to the next level over `move` s; levels U(-amp, amp); seeded.
    Peak rate of a move = 1.5 * |dlevel| / move."""
    HORIZON_S = 600.0

    def __init__(self, amp, seed, hold=(2.0, 4.0), move=1.5, center=0.0):
        rng = np.random.default_rng(seed)
        t, lv = 0.0, rng.uniform(-amp, amp); self.knots = []   # (t_start_move, t_end_move, from, to)
        while t < self.HORIZON_S:
            t += rng.uniform(*hold); new = rng.uniform(-amp, amp)
            self.knots.append((t, t + move, lv, new)); t += move; lv = new
        self.lv0 = float(self.knots[0][2]); self.center = center
        self.params = {"path": "holdmove", "amp": amp, "seed": seed, "hold": list(hold), "move": move, "center": center}

    def bearing(self, t):
        t = np.asarray(t, dtype=float); out = np.full(t.shape, self.lv0)
        for a, b, f, g in self.knots:
            if a > t.max(): break
            u = np.clip((t - a) / (b - a), 0.0, 1.0); m = t >= a
            out = np.where(m, f + (g - f) * (u * u * (3 - 2 * u)), out)
        return self.center + out


class StepPath:
    """center + amp for `period` s, then center - amp for `period` s, and so on (starts at +amp).
    A step is a jump in ONE frame: good for measuring latency and step response.
    jitter > 0 (M8 latency test): every hold lasts period + U(-jitter, +jitter) s, seeded, so the jumps
    cannot phase-lock to the 135 ms camera frame period."""

    HORIZON_S = 3600.0

    def __init__(self, amp, period, center=0.0, jitter=0.0, seed=1):
        self.params = {"path": "step", "amp": amp, "period": period, "center": center}
        self.edges = None
        if jitter > 0:
            if jitter >= period:
                raise ValueError("jitter must be smaller than period")
            rng = np.random.default_rng(seed)
            n = int(self.HORIZON_S / (period - jitter)) + 2
            self.edges = np.cumsum(rng.uniform(period - jitter, period + jitter, n))   # jump times
            self.params.update(jitter=jitter, seed=seed)

    def bearing(self, t):
        p = self.params
        t = np.asarray(t, dtype=float)
        if self.edges is None:
            k = np.floor(t / p["period"]).astype(int)
        else:
            k = np.searchsorted(self.edges, t, side="right")
        return p["center"] + np.where(k % 2 == 0, p["amp"], -p["amp"])


class RandomPath:
    """Smooth random path = sum of N sines with random frequencies and phases (seeded).

    Guarantees (because |sin| <= 1 and |d/dt sin| <= 2 pi f):
      |bearing - center| <= sum(a_i) <= amp
      |rate|             <= sum(a_i * 2 pi f_i) <= max_rate
    The same seed always gives the same path, so a PID trial and an RL trial can see the same target.
    """

    def __init__(self, amp, max_rate, seed, fmax=0.5, n=6, center=0.0):
        rng = np.random.default_rng(seed)
        freqs = rng.uniform(0.05, fmax, n)
        phases = rng.uniform(0, 2 * math.pi, n)
        weights = rng.uniform(0.5, 1.0, n)
        amps = weights / weights.sum() * amp                 # sum(amps) = amp
        rate = float(np.sum(amps * 2 * math.pi * freqs))
        if rate > max_rate:                                  # too fast: shrink everything
            amps *= max_rate / rate
        self.freqs, self.phases, self.amps = freqs, phases, amps
        self.params = {"path": "random", "amp": amp, "max_rate": max_rate, "seed": seed,
                       "fmax": fmax, "n": n, "center": center,
                       "amp_bound": float(amps.sum()),
                       "rate_bound": float(np.sum(amps * 2 * math.pi * freqs))}

    def bearing(self, t):
        t = np.asarray(t, dtype=float)[..., None]            # broadcast over the N sines
        s = np.sum(self.amps * np.sin(2 * math.pi * self.freqs * t + self.phases), axis=-1)
        return self.params["center"] + s


class ClampedPath:
    """Wraps a path so the dot never leaves the screen (and records the limit in params)."""

    def __init__(self, path, limit_deg):
        self.inner = path
        self.limit = limit_deg
        self.params = dict(path.params, clamp_deg=round(limit_deg, 3))

    def bearing(self, t):
        return np.clip(self.inner.bearing(t), -self.limit, self.limit)


def fit_amplitude(center, amp, limit, name="amp"):
    """Shrink amp so center ± amp fits in ±limit. Returns (amp, warning or None)."""
    room = limit - abs(center)
    if room <= 0:
        raise ValueError(f"center/bearing {center:+.1f}° is outside the screen (limit ±{limit:.1f}°)")
    if abs(amp) <= room:
        return amp, None
    return room, f"{name} {amp:.1f}° does not fit on the screen, using {room:.1f}° (limit ±{limit:.1f}°)"


class RampPath:
    """M11b: the excursion from `center` grows with a smoothstep over `ramp` s from t = 0 (zero before): no full-speed start for a cold filter, no step for a still dot."""

    def __init__(self, inner, center, ramp):
        self.inner, self.center, self.ramp = inner, center, ramp
        self.params = dict(inner.params, ramp=ramp)

    def bearing(self, t):
        t = np.asarray(t, dtype=float)
        u = np.clip(t / self.ramp, 0.0, 1.0)
        return self.center + (self.inner.bearing(t) - self.center) * (u * u * (3 - 2 * u))


def make_path(kind, limit_deg, bearing=0.0, amp=15.0, freq=0.2, period=2.0,
              max_rate=60.0, seed=None, fmax=0.5, jitter=0.0, ramp=0.0):
    """Build the path the CLI asked for, made to fit in ±limit_deg. Returns (path, warnings)."""
    warnings = []
    if kind == "still":
        if abs(bearing) > limit_deg:
            warnings.append(f"bearing {bearing:.1f}° clamped to ±{limit_deg:.1f}°")
        still = ClampedPath(StillPath(bearing), limit_deg)
        return (ClampedPath(RampPath(still, 0.0, ramp), limit_deg) if ramp > 0 else still), warnings
    amp, warn = fit_amplitude(bearing, amp, limit_deg)
    if warn:
        warnings.append(warn)
    if kind == "sine":
        path = SinePath(amp, freq, bearing)
    elif kind == "holdmove":
        path = HoldMovePath(amp, 1 if seed is None else seed, center=bearing)
    elif kind == "triangle":
        path = TrianglePath(amp, freq, bearing)
    elif kind == "step":
        path = StepPath(amp, period, bearing, jitter, 1 if seed is None else seed)
    elif kind == "random":
        if seed is None:
            seed = int(np.random.SeedSequence().entropy % 1_000_000)   # new seed, logged in the header
        path = RandomPath(amp, max_rate, seed, fmax, center=bearing)
    else:
        raise ValueError(f"unknown path {kind!r}")
    if ramp > 0 and kind in ("sine", "triangle", "holdmove", "random"):
        path = RampPath(path, bearing, ramp)
    return ClampedPath(path, limit_deg), warnings
