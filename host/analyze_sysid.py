"""M8 system identification: turn the test logs into the numbers the simulator needs (rl/measured.json).

Usage (from the repo root):
    python3 host/analyze_sysid.py results/M8/*.csv            # finds out which test each log is
    python3 host/analyze_sysid.py --latency a.csv --scale b.csv --still c.csv --step d.csv --rev e.csv [--wiggle f.csv]
Output: one line per parameter, a plot per test in figures/M8/, and rl/measured.json.

The logs are written by host/target_screen.py (see serial_link.py for the columns). The ESP32 runs the
test sequence named on the command line it gets (target_screen.py --send "TEST ..."):

  log kind  ESP32 command    host dot (target_screen.py)                        gives
  latency   TEST HOLD 0      --path step --amp 5 --period 1.5 --duration 60      typical hidden delay (cross-check), frame period, proc
  scale     TEST HOLD 0      --path sine --amp 20 --freq 0.2 --duration 60       half field of view, boresight, hidden delay of every frame
  still     TEST HOLD 0      --path still --bearing 0 --duration 60              centroid noise, frame drops, gyro drift
  step      TEST STEP        --path still --duration 18                          servo lag tau, top speed vmax
  rev       TEST REV         --path still --duration 44                          reversal hysteresis = deadband + backlash, gain
  wiggle    TEST HOLD 0      --path still --duration 30, label "wiggle"          backlash alone (push the turntable by hand)

How each number is found is explained in the function that computes it.
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(HERE, "..", "host")):
    sys.path.insert(0, p)
from analyze_tracking import read_log, frames_of, find_columns, device_rows, clock_fit, bearing_at  # noqa: E402

DT = 0.02
E_TO_DEG_GUESS = 26.3
STEP_HOLD_S = 1.5                     # TEST STEP holds each level this long
KINDS = ["latency", "scale", "still", "step", "rev", "wiggle"]
# LOG columns used when a log has no "LOG Header:" line (M6+ firmware; extra columns at the end are fine)
DEFAULT_COLUMNS = "time_s,dt_ms,fresh,age_ms,cx,e,I,theta_track,theta,pan,pan_rate,clamped,pan_valid,pan_sat"


# ============================================================================ reading

class Log:
    """One test log: device rows as arrays (device time) + the screen frames + the clock fit."""

    def __init__(self, path, columns=None):
        self.path = path
        self.meta, rows = read_log(path)
        self.sent = [r["line"] for r in rows if r["kind"] == "sent"]
        self.ft, self.fb, self.fphase = frames_of(rows)
        has_header = any(r["kind"] == "serial" and r["line"].startswith("LOG Header:") for r in rows)
        d = device_rows(rows, find_columns(rows, columns or (None if has_header else DEFAULT_COLUMNS)), "LOG,")
        if not d:
            raise SystemExit(f"{path}: no data rows from the ESP32")

        def col(*names, default=math.nan):            # LOG text rows and M7 JSON frames use different names
            for n in names:
                if n in d[0]:
                    return np.array([r.get(n, math.nan) for r in d], dtype=float)
            return np.full(len(d), default)
        self.t = col("time_s")
        self.host = col("_host_t")
        self.age = col("age_ms", "frame_age_ms") / 1000.0
        self.e = col("e")
        self.theta = col("theta", "theta_cmd")
        self.pan = col("pan")
        self.fresh = col("fresh", "target_fresh") > 0.5
        self.sat = col("pan_sat", "pan_saturated", default=0.0) > 0.5   # gyro clipped: pan under-reads
        to_host = clock_fit(self.t, self.host)        # device time -> host time (offset + drift)
        a = to_host(0.0)
        b = to_host(1.0) - a
        self.to_host = to_host
        self.to_device = lambda h: (np.asarray(h) - a) / b

    def frames(self):
        """One entry per camera result: the row where the age dropped = the result just arrived.
        stamp = device time of capture_us (= exposure + hidden delay)."""
        new = np.flatnonzero(np.diff(self.age) < -0.001) + 1
        new = new[np.isfinite(self.age[new]) & (self.age[new] < 0.5)]
        return {"row": new, "stamp": self.t[new] - self.age[new], "age": self.age[new],
                "valid": self.fresh[new], "e": self.e[new]}

    def kind(self):
        """Which test is this? From the command that was sent, the dot path and the file name."""
        cmd = " ".join(self.sent).upper()
        path = (self.meta.get("path") or {}).get("path")
        name = os.path.basename(self.path).lower()
        if "TEST STEP" in cmd:
            return "step"
        if "TEST REV" in cmd:
            return "rev"
        if "wiggle" in name:
            return "wiggle"
        return {"step": "latency", "sine": "scale", "still": "still"}.get(path)


def robust_std(x):
    x = np.asarray(x)
    return float(1.4826 * np.median(np.abs(x - np.median(x)))) if len(x) else math.nan


# ============================================================================ the tests

def latency(log):
    """Typical hidden delay (exposure -> capture_us), frame period, jitter and detection time.

    The dot jumps every 2 s while the servo stands still. For each jump at device time tj:
      the LAST frame that still shows the old position was exposed before tj  -> hidden > stamp_prev - tj
      the FIRST frame that shows the new position was exposed after tj      -> hidden < stamp_new  - tj
    Each jump gives an interval. The jumps fall at different moments of the 135 ms frame cycle,
    so the intervals overlap only near the true value: we take the value inside the most intervals."""
    f = log.frames()
    run = log.fphase == "run"
    jumps = np.flatnonzero(np.abs(np.diff(log.fb)) > 1.0) + 1
    jumps = [j for j in jumps if run[j]]
    tj_all = log.to_device(log.ft[jumps])
    lows, highs, aligned = [], [], []
    for tj in tj_all:
        v = f["valid"]
        before = f["e"][v & (f["stamp"] > tj - 0.5) & (f["stamp"] < tj)]
        after = f["e"][v & (f["stamp"] > tj + 0.45) & (f["stamp"] < tj + 1.0)]
        if len(before) < 2 or len(after) < 2:
            continue
        e0, e1 = np.median(before), np.median(after)
        if abs(e1 - e0) < 0.05:
            continue
        idx = np.flatnonzero(v & (f["stamp"] > tj - 0.5) & (f["stamp"] < tj + 0.45))
        changed = [i for i in idx if abs(f["e"][i] - e0) > 0.5 * abs(e1 - e0)]
        if not changed or changed[0] == idx[0]:
            continue
        k = list(idx).index(changed[0])
        lows.append(f["stamp"][idx[k - 1]] - tj)
        highs.append(f["stamp"][idx[k]] - tj)
        aligned.append((f["stamp"][idx] - tj, (f["e"][idx] - e0) / (e1 - e0)))
    if not lows:
        raise SystemExit(f"{log.path}: no usable dot jumps (is the dot in view? did it jump?)")
    lows, highs = np.array(lows), np.array(highs)
    # The intervals overlap only near the true value: take the middle of the region inside most intervals.
    # (If the delay changes from frame to frame, this is a typical value; scale() measures the spread.)
    grid = np.arange(0.0, 0.4, 0.0005)
    cover = np.array([np.sum((lows < g) & (g <= highs)) for g in grid])
    best = grid[cover == cover.max()]
    hidden = float((best.min() + best.max()) / 2)
    d = np.diff(f["stamp"])
    period = float(np.median(d))
    normal = d[d < 1.5 * period]
    proc = float(np.mean(f["age"]) - DT / 2)                  # the result waits on average half a tick
    ages = log.age[log.age < 0.5]
    out = {"hidden_jump": hidden, "jumps_used": int(len(lows)), "jumps_agreeing": int(cover.max()),
           "period": period, "period_jitter": float(np.std(normal)), "proc": proc,
           "age_on_arrival": [float(f["age"].min()), float(f["age"].max())],
           "mean_age": float(np.mean(ages))}
    return out, {"aligned": aligned, "lows": lows, "highs": highs, "hidden": hidden}


def scale(log, hidden_guess):
    """Half field of view, boresight, and the hidden delay of EVERY frame. The servo stands still at 0 deg,
    the dot moves on a sine (+-20 deg, 0.2 Hz).
    1. For every frame take the bearing on the screen at (stamp - hidden_guess) and fit
          e = -tan(bearing - pan0 - boresight) / tan(hfov).
    2. Then turn it around: e says WHERE the dot was when the picture was taken, the screen log says WHEN
       the dot was there. hidden = stamp - that time, for every frame where the dot moved fast (> 12 deg/s).
       The firmware stamps capture_us when esp_camera_fb_get() returns (fb_count 1, GRAB_WHEN_EMPTY), so
       this delay changes from frame to frame: we report its distribution. The sim uses hidden + U(0, J)."""
    f = log.frames()
    v = f["valid"]
    stamp, e = f["stamp"][v], f["e"][v]
    flip_t = log.to_device(log.ft) + 1 / 120                       # a flip is on the glass for 1/60 s: use its middle
    screen = lambda t: np.interp(t, flip_t, log.fb)
    pan0 = float(np.nanmedian(log.pan[log.t < log.t[0] + 2.0]))   # turntable is still: IMU change = drift only
    rel = screen(stamp - hidden_guess) - pan0
    ok = np.abs(rel) < 25
    best = (math.inf, 0, 0)
    for b0 in np.arange(-5, 5, 0.01):
        x = -np.tan(np.radians(rel[ok] - b0))
        k = float(np.sum(x * e[ok]) / np.sum(x * x))              # least squares for k = 1/tan(hfov)
        sse = float(np.sum((e[ok] - k * x) ** 2))
        if sse < best[0]:
            best = (sse, b0, k)
    _, b0, k = best
    resid = e[ok] - k * -np.tan(np.radians(rel[ok] - b0))
    # 2. per-frame hidden delay
    seen = pan0 + b0 + np.degrees(np.arctan(-e / k))               # dot bearing when the picture was taken
    lags = np.arange(0.0, 0.35, 0.001)
    hidden = []
    for s_i, b_i in zip(stamp, seen):
        b_path = screen(s_i - lags)
        rate = np.gradient(b_path, -0.001)
        i = int(np.argmin(np.abs(b_path - b_i)))
        if abs(rate[i]) > 12 and abs(b_path[i] - b_i) < 0.5:
            hidden.append(lags[i])
    hidden = np.array(hidden)
    # spread: a uniform 0..J has std J/sqrt(12). The 60 Hz screen adds its own 0..16.7 ms: take that out.
    J = float(math.sqrt(max(12 * np.var(hidden) - (1 / 60) ** 2, 0.0))) if len(hidden) > 10 else 0.0
    h = float(np.mean(hidden) - J / 2) if len(hidden) else hidden_guess
    return ({"hfov": math.degrees(math.atan(1 / k)), "boresight": float(b0), "noise_e_moving": float(np.std(resid)),
             "frames_used": int(ok.sum()), "hidden": h, "hidden_jitter": J, "hidden_mean": float(np.mean(hidden)),
             "hidden_p05_p50_p95": [float(x) for x in np.percentile(hidden, [5, 50, 95])], "hidden_frames": int(len(hidden)),
             "L0_recommended": float(np.mean(hidden))},
            {"rel": rel[ok], "e": e[ok], "k": k, "b0": b0, "hidden": hidden})


def still(log):
    """Centroid noise, frame drops, gyro drift. Dot and servo both still for 60 s.
    noise_e: spread of e from frame to frame (std of differences / sqrt 2, the top 2 % thrown away).
    drop: share of frames without a valid target.  gyro_bias: slope of the IMU pan (the turntable does not move)."""
    f = log.frames()
    e = f["e"][f["valid"]]
    d = np.diff(e)
    d = d[np.abs(d) <= np.percentile(np.abs(d), 98)] if len(d) > 10 else d
    slope = float(np.polyfit(log.t - log.t[0], log.pan, 1)[0])
    return ({"noise_e": float(np.std(d) / math.sqrt(2)), "drop": float(1 - np.mean(f["valid"])),
             "gyro_bias": slope, "frames": int(len(f["valid"]))}, {"t": log.t - log.t[0], "pan": log.pan, "e": e})


def servo_response(size, ticks, tau, vmax):
    """The simulator's servo model (rl/sim.py) for a step of `size` deg in the direction it was
    already going (so deadband and backlash do not show). Returns the turntable angle after each tick.
    vmax may be an array: then one column per vmax."""
    vmax = np.asarray(vmax, dtype=float)
    x, out, h = np.zeros_like(vmax), [], DT / 4
    for _ in range(ticks):
        for _ in range(4):
            move = (size - x) * (1 - math.exp(-h / tau))
            x = x + np.clip(move, -vmax * h, vmax * h)
        out.append(x)
    return np.array(out)


def step(log):
    """Servo lag tau and top speed vmax from TEST STEP (big jumps of the command, no speed limit).
    Only steps in the same direction as the one before are used (no backlash/deadband in them).
    Grid search over (tau, vmax) with the simulator's own servo model. If the steps are never fast
    enough to hit the top speed, vmax can not be seen: then only a lower bound is reported."""
    jumps = np.flatnonzero(np.abs(np.diff(log.theta)) > 2.0) + 1
    n = int(1.2 / DT)
    steps, last_dir, saturated = [], 0, 0
    for i in jumps:
        direction = np.sign(log.theta[i] - log.theta[i - 1])
        if direction == last_dir and i + n < len(log.pan) and np.any(log.sat[i:i + n + 1]):
            saturated += 1                                         # clipped gyro: this step's pan is wrong
        elif direction == last_dir and i + n < len(log.pan):
            y = log.pan[i:i + n + 1] - log.pan[i]                  # row i: pan read BEFORE the new command acted
            steps.append((y, float(np.mean(y[-10:]))))
        last_dir = direction
    if saturated:
        print(f"  step: skipped {saturated} step(s) where the gyro saturated (pan_sat = 1)")
    if not steps:
        raise SystemExit(f"{log.path}: no usable steps" + (" (all saturated: check the gyro range, M6 B2)" if saturated else ""))
    taus, vmaxes = np.arange(0.01, 0.2, 0.0025), np.arange(100, 1525, 25)

    def sse(tau):                                                  # one row of the table: all vmax at once
        return sum(np.sum((y[1:, None] - servo_response(size, n, tau, vmaxes)) ** 2, axis=0) for y, size in steps)
    table = np.array([sse(t) for t in taus])
    i, j = np.unravel_index(np.argmin(table), table.shape)
    tau, vmax = float(taus[i]), float(vmaxes[j])
    lower_bound = table[i, -1] <= table[i, j] * 1.02 + 1e-9        # faster servo would fit as well
    if lower_bound:
        fastest = max(np.max(np.diff(y)) for y, _ in steps) / DT
        vmax = float(max(fastest, vmaxes[j]))
    return ({"tau": tau, "vmax": vmax, "vmax_is_lower_bound": bool(lower_bound), "steps_used": len(steps)},
            {"steps": steps, "tau": tau, "vmax": vmax, "n": n})


def rev(log):
    """Reversal hysteresis H = deadband + backlash, and the gain (turntable deg per command deg).
    (pan = g*theta + c + drift*t: the IMU drift during the test is fitted at the same time.)
    TEST REV walks the command up and down in 0.25 deg steps. At the end of every step we take the pan.
    While the turntable follows:  going up  pan = g*theta + c_up,   going down  pan = g*theta + c_down.
    After each reversal it does not move until the command has crossed the gap:  H = (c_down - c_up) / g."""
    change = np.flatnonzero(np.diff(log.theta) != 0) + 1
    bounds = np.concatenate([[0], change, [len(log.theta)]])
    levels = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b - a >= 5:
            levels.append((log.theta[a], float(np.mean(log.pan[b - 5:b])), log.t[b - 1] - log.t[0]))
    th, pa, tl = (np.array([x[i] for x in levels]) for i in range(3))
    direction = np.sign(np.diff(th))
    moved = np.diff(pa) * direction > 0.5 * np.abs(np.diff(th))
    small = np.abs(np.diff(th)) < 1.0                              # the staircase, not the jump to the start
    use = moved & small & np.concatenate([[False], (moved & small)[:-1]])   # this AND the previous step moved fully
    up, down = use & (direction > 0), use & (direction < 0)
    if up.sum() < 3 or down.sum() < 3:
        raise SystemExit(f"{log.path}: the turntable hardly moved in TEST REV")
    x, y, both = th[1:], pa[1:], up | down
    # the gyro drifts a little during the 40 s: fit that too (drift * time)
    A = np.column_stack([x[both], up[both].astype(float), down[both].astype(float), tl[1:][both]])
    g, c_up, c_down, drift = np.linalg.lstsq(A, y[both], rcond=None)[0]
    pa = pa - drift * tl                                           # drift removed, for the plot
    H = float((c_down - c_up) / g)
    return ({"hysteresis": H, "gain": float(g), "levels_used": int(use.sum()), "rev_drift": float(drift)},
            {"th": th, "pa": pa, "g": g, "c_up": c_up, "c_down": c_down})


def wiggle(log):
    """Backlash alone. Servo holds still; push the turntable gently left, let go, wait 1 s, push right,
    let go, wait 1 s, 5 times or more. The turntable rests at one end of the gap or the other.
    backlash = median jump between one resting angle and the next (jumps, not levels: the gyro drift cancels)."""
    k = int(0.3 / DT)
    rest = [np.median(log.pan[i:i + k]) for i in range(0, len(log.pan) - k, k)
            if np.std(log.pan[i:i + k]) < 0.15]
    jumps = np.abs(np.diff(rest))
    jumps = jumps[jumps > 0.3]                                     # the turntable moved to the other side
    if len(jumps) < 3:
        raise SystemExit(f"{log.path}: not enough pushes found (need 3 or more)")
    return ({"backlash_wiggle": float(np.median(jumps)), "pushes": int(len(jumps))},
            {"t": log.t - log.t[0], "pan": log.pan, "jumps": jumps})


# ============================================================================ plots

def plots(name, data, fig_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(fig_dir, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 4))
    if name == "latency":
        for t, y in data["aligned"]:
            ax.plot(t * 1000, y, ".-", alpha=0.4)
        ax.axvline(data["hidden"] * 1000, color="k", label=f"hidden delay {data['hidden'] * 1000:.0f} ms")
        ax.set_xlabel("frame time stamp - dot jump (ms)"), ax.set_ylabel("e change (0 = old, 1 = new position)")
    elif name == "scale":
        ax.plot(data["rel"], data["e"], ".", ms=3, label="frames")
        r = np.linspace(data["rel"].min(), data["rel"].max(), 100)
        ax.plot(r, -data["k"] * np.tan(np.radians(r - data["b0"])), "k", label="fit")
        ax.set_xlabel("dot bearing - pan (deg)"), ax.set_ylabel("e")
        hd = data["hidden"] * 1000
        ax.set_title(f"hidden delay per frame: p5 {np.percentile(hd, 5):.0f}, median {np.median(hd):.0f}, "
                     f"p95 {np.percentile(hd, 95):.0f} ms ({len(hd)} frames)", fontsize=9)
    elif name == "still":
        ax.plot(data["t"], data["pan"], label="IMU pan (turntable still)")
        ax.set_xlabel("time (s)"), ax.set_ylabel("pan (deg)")
    elif name == "step":
        t = np.arange(data["n"] + 1) * DT
        for y, size in data["steps"]:
            ax.plot(t, y, ".", ms=3)
            ax.plot(t[1:], servo_response(size, data["n"], data["tau"], data["vmax"]), "k", lw=0.8)
        ax.set_xlabel("time after the command (s)"), ax.set_ylabel("pan change (deg)")
        ax.set_title(f"tau {data['tau'] * 1000:.0f} ms, vmax {data['vmax']:.0f} deg/s")
    elif name == "rev":
        ax.plot(data["th"], data["pa"], ".-", ms=4)
        th = np.linspace(data["th"].min(), data["th"].max(), 10)
        ax.plot(th, data["g"] * th + data["c_up"], "k--", lw=0.8, label="going up")
        ax.plot(th, data["g"] * th + data["c_down"], "k:", lw=0.8, label="going down")
        ax.set_xlabel("command theta (deg)"), ax.set_ylabel("pan (deg)")
    elif name == "wiggle":
        ax.plot(data["t"], data["pan"])
        ax.set_title(f"backlash = median jump {np.median(data['jumps']):.2f} deg ({len(data['jumps'])} pushes)")
        ax.set_xlabel("time (s)"), ax.set_ylabel("pan (deg)")
    ax.grid(alpha=0.3)
    if ax.get_legend_handles_labels()[0]:
        ax.legend()
    fig.tight_layout()
    out = os.path.join(fig_dir, f"sysid-{name}.png")
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


# ============================================================================ main

PARAMS = {  # name: (unit, which test, how)
    "hidden": ("s", "scale", "per-frame exposure -> capture_us delay: mean - J/2 (shortest)"),
    "hidden_jitter": ("s", "scale", "spread J of that delay (uniform 0..J per frame), sqrt(12 var - (1/60)^2)"),
    "period": ("s", "latency", "median time between frame stamps"),
    "proc": ("s", "latency", "mean frame age when a result arrives - 10 ms"),
    "hfov": ("deg", "scale", "fit e = -tan(bearing - pan - boresight)/tan(hfov)"),
    "boresight": ("deg", "scale", "same fit (includes IMU zero vs screen 0)"),
    "noise_e": ("e", "still", "frame-to-frame std of e / sqrt 2"),
    "drop": ("-", "still", "share of frames without a valid target"),
    "gyro_bias": ("deg/s", "still", "slope of the IMU pan while the turntable is still"),
    "tau": ("s", "step", "grid fit of the sim's servo model"),
    "vmax": ("deg/s", "step", "grid fit of the sim's servo model"),
    "gain": ("-", "rev", "slope of pan vs command"),
    "deadband": ("deg", "rev", "hysteresis x gain - backlash"),
    "backlash": ("deg", "rev", "wiggle test, else 2/3 of the hysteresis (assumed split)"),
}


def analyze(files, out_json, fig_dir, plot=True):
    results, sources = {}, {}
    logs = {k: Log(p) for k, p in files.items() if p}
    if "latency" in logs:
        results["latency"], data = latency(logs["latency"])
        plot and plots("latency", data, fig_dir)
    hidden = results.get("latency", {}).get("hidden_jump", 0.075)
    for kind, fn in [("scale", lambda l: scale(l, hidden)), ("still", still), ("step", step), ("rev", rev),
                     ("wiggle", wiggle)]:
        if kind in logs:
            results[kind], data = fn(logs[kind])
            plot and plots(kind, data, fig_dir)
    flat = {k: v for r in results.values() for k, v in r.items()}
    if "hidden" not in flat and "hidden_jump" in flat:               # no sine test: the dot-jump value, no spread
        flat["hidden"], flat["hidden_jitter"] = flat["hidden_jump"], 0.0
    if "hidden" in flat and "mean_age" in flat:
        flat["latency_total_mean"] = flat["hidden"] + flat["hidden_jitter"] / 2 + flat["mean_age"]
    params = {}
    for name, (unit, test, how) in PARAMS.items():
        if name in flat:
            params[name] = {"value": flat[name], "unit": unit, "test": test, "how": how}
    if "hysteresis" in flat:
        H = flat["hysteresis"]
        bl = flat.get("backlash_wiggle")
        split = "wiggle test" if bl is not None else "assumed: backlash = 2/3 of the hysteresis"
        gap = H * flat.get("gain", 1.0)                  # hysteresis in turntable degrees = deadband + backlash
        bl = min(bl, gap) if bl is not None else 2 * gap / 3
        params["backlash"] = {"value": bl, "unit": "deg", "test": "rev+wiggle", "how": split}
        params["deadband"] = {"value": max(gap - bl, 0.0), "unit": "deg", "test": "rev",
                              "how": "hysteresis x gain - backlash"}
    if flat.get("vmax_is_lower_bound") and "vmax" in params:
        params["vmax"]["how"] += " (LOWER BOUND only: the steps never reached top speed)"
    out = {"schema": "droids-measured/1", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
           "files": {k: os.path.abspath(p) for k, p in files.items() if p},
           "params": params, "extra": {k: v for k, v in flat.items() if k not in params}}
    os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
    json.dump(out, open(out_json, "w"), indent=1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="*", help="test logs; the kind of each is detected")
    for k in KINDS:
        ap.add_argument(f"--{k}", help=f"the {k} log (overrides detection)")
    ap.add_argument("--out", default=os.path.join("rl", "measured.json"))
    ap.add_argument("--fig-dir", default=os.path.join("figures", "M8"))
    ap.add_argument("--no-plot", action="store_true")
    a = ap.parse_args(argv)
    files = {}
    for p in a.logs:
        k = Log(p).kind()
        print(f"{p}: {k or 'unknown test (use --latency/--scale/...)'}")
        if k:
            files[k] = p
    files.update({k: getattr(a, k) for k in KINDS if getattr(a, k)})
    out = analyze(files, a.out, a.fig_dir, plot=not a.no_plot)
    for name, p in out["params"].items():
        print(f"  {name:10s} {p['value']:10.4f} {p['unit']:6s} ({p['test']}: {p['how']})")
    for name, v in out["extra"].items():
        print(f"  ({name} = {v})")
    print(f"-> {a.out}")
    return out


if __name__ == "__main__":
    main()
