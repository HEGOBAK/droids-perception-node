"""Make fake M8/M9 logs FROM THE SIMULATOR, in exactly the CSV format target_screen.py writes.

Used by the tests: we know the true flaw parameters, so we can check that analyze_sysid.py finds them,
and that sim_vs_real.py can replay a run. It also emulates the ESP32 side:
  - the M8 test sequences (TEST HOLD / TEST STEP / TEST REV) and the closed-loop controllers,
  - "LOG,..." text rows (or decoded M7 telemetry frames as JSON),
  - the device clock (own offset + 40 ppm drift) and a bursty USB delay before the host stamps a row.
"""
import csv
import json
import math
import os
import sys

import numpy as np

RL_CHU = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.path.join(RL_CHU, "..", "host")
sys.path[:0] = [RL_CHU, HOST]
import target_paths as tp                      # noqa: E402
from sim import Rig, DT, limit, is_fresh       # noqa: E402

HEADER = "LOG Header: time_s,dt_ms,fresh,age_ms,cx,e,I,theta_track,theta,pan,pan_rate,clamped,pan_valid"
COLUMNS = ["host_t", "trial_t", "phase", "kind", "bearing_deg", "x_px", "line"]
STEP_LEVELS = [-30, -25, -15, 5, 30, 25, 15, -5, -30, 0]          # TEST STEP: 1.5 s each, no speed limit


def test_command(cmd, t):
    """Servo command (deg) of an M8 test sequence, t = seconds since the command arrived."""
    if cmd.startswith("TEST STEP"):
        k = int(t / 1.5)
        return float(STEP_LEVELS[k]) if k < len(STEP_LEVELS) else 0.0
    if cmd.startswith("TEST REV"):
        if t < 2.0:
            return -4.0
        k = int((t - 2.0) / 0.3)
        if k >= 128:
            return 0.0
        half, j = divmod(k, 32)
        return -4.0 + 0.25 * (j + 1) if half % 2 == 0 else 4.0 - 0.25 * (j + 1)
    return float(cmd.split()[2]) if len(cmd.split()) > 2 else 0.0   # TEST HOLD <deg>


def make_log(out, params, path, duration, command="TEST HOLD 0", controller=None, seed=1,
             fmt="text", wiggle=False, display_lag=0.008, countdown=3.0, hold=1.5, distance_mm=220.0):
    """Write one fake trial log. path = a target_paths path object (what the screen shows).
    controller = None (run the TEST command) or an object with track(sensors) -> theta (closed loop)."""
    rng = np.random.default_rng(seed)
    geom = tp.Geometry(1470, 5.0, distance_mm)
    host0 = 1000.0                                     # host clock (perf_counter) when the log opened
    t_start = host0 + countdown                        # trial_t = 0
    offset, drift = 1000.0 - 37.0, 40e-6              # host = device * (1 + drift) + offset
    to_host = lambda dev: dev * (1 + drift) + offset
    dev0 = (host0 - offset) / (1 + drift)              # device time at sim t = 0

    def screen_bearing(h):                             # what the screen shows at host time h
        flips = np.floor((h - host0) * 60 + 1e-6) / 60 + host0      # (+1e-6: j/60*60 must not round down)
        trial_t = np.clip(flips - t_start, 0, duration)
        return float(path.bearing(trial_t))

    rig = Rig(params, lambda t: screen_bearing(to_host(dev0 + t) - display_lag), seed + 1)
    rows = []
    total = countdown + duration + hold
    for j in range(int(total * 60)):                   # display flips at 60 Hz
        h = host0 + j / 60
        trial_t = h - t_start
        phase = "countdown" if trial_t < 0 else "run" if trial_t < duration else "done"
        b = screen_bearing(h)
        rows.append([h, trial_t, phase, "frame", b, float(geom.bearing_to_x(b)), ""])
    rows.append([host0 + 0.0005, -countdown, "countdown", "serial", math.nan, math.nan, HEADER])
    if controller is None:
        rows.append([host0 + 0.001, -countdown, "countdown", "sent", math.nan, math.nan, command])
    arrival, theta, last_push = host0, 0.0, -1.0
    if controller:
        controller.reset()
    for k in range(int(total / DT)):
        s = rig.read()
        dev = dev0 + s["now"]
        if controller is None:
            want = test_command(command, s["now"])
            theta = want if command.startswith(("TEST STEP", "TEST REV")) else limit(want, theta)
        else:
            theta = limit(controller.track(s), theta)
        if wiggle and s["now"] - last_push >= 1.0 and s["now"] > 2.0:   # a hand pushes the turntable
            side = 1 if int(s["now"]) % 2 else -1
            rig.pan = rig.x + side * params["backlash"] / 2
            last_push = s["now"]
        capture_s, valid, e = s["frame"]
        fresh = is_fresh(s)
        age_ms = (s["now"] - capture_s) * 1000 if capture_s >= 0 else dev * 1000
        cx = 79.5 + 79.5 * e if valid else 0.0
        I = getattr(controller, "I", 0.0)
        if fmt == "text":
            line = (f"LOG,{dev:.3f},{DT * 1000:.2f},{int(fresh)},{age_ms:.0f},{cx:.1f},{e if fresh else 0.0:+.3f},"
                    f"{I:+.3f},{theta:+.1f},{theta:+.2f},{s['pan_meas']:+.2f},{s['pan_rate']:+.1f},0,1")
        else:                                          # an M7 telemetry frame, decoded (host/telemetry.py keys)
            line = json.dumps({"kind": "sample", "seq": k % 65536, "t_us": int(dev * 1e6), "time_s": int(dev * 1e6) / 1e6,
                               "cx": round(cx, 1) if valid else None, "target_valid": bool(valid),
                               "frame_age_ms": min(int(round(age_ms)), 65535), "e": round(e if fresh else 0.0, 4),
                               "theta_cmd": round(theta, 2), "pan": round(s["pan_meas"], 2), "I": round(I, 4),
                               "mode": "PID", "flags": int(fresh), "target_fresh": bool(fresh), "clamped": False,
                               "pan_valid": True})
        delay = rng.exponential(0.002) + (rng.uniform(0.01, 0.04) if rng.random() < 0.05 else 0.0)
        arrival = max(arrival, to_host(dev) + delay)   # rows arrive in order, sometimes in bursts
        b_now = screen_bearing(arrival)
        rows.append([arrival, arrival - t_start, "run", "serial", b_now, float(geom.bearing_to_x(b_now)), line])
        rig.step(theta)
    rows.sort(key=lambda r: r[0])
    meta = {"started": "synthetic", "path": path.params, "distance_mm": distance_mm, "px_per_mm": 5.0,
            "screen_size": [1470, 956], "duration": duration, "countdown": countdown,
            "mode": getattr(controller, "mode", None), "synthetic_params": params}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", newline="") as f:
        f.write("# target_screen.py trial log. Columns explained in host/serial_link.py\n")
        f.write("# meta=" + json.dumps(meta) + "\n")
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([f"{r[0]:.6f}", f"{r[1]:.6f}", r[2], r[3], f"{r[4]:.4f}", f"{r[5]:.2f}", r[6]])
    return out


TRUE = {"tau": 0.06, "vmax": 300.0, "deadband": 1.0, "backlash": 2.0, "gain": 0.97, "period": 0.135,
        "proc": 0.057, "hidden": 0.07, "hidden_jitter": 0.03, "drop": 0.02, "noise_e": 0.003, "hfov": 26.3, "boresight": 0.6,
        "gyro_bias": 0.04}


def make_m8_set(folder, params=TRUE, fmt="text", seed=1):
    """All six M8 logs, like Chu would record them."""
    P = lambda *a: os.path.join(folder, *a)
    return {
        "latency": make_log(P("hold-step.csv"), params, tp.StepPath(5, 1.5), 60, "TEST HOLD 0", seed=seed, fmt=fmt),
        "scale": make_log(P("hold-sine.csv"), params, tp.SinePath(20, 0.2), 60, "TEST HOLD 0", seed=seed + 1, fmt=fmt),
        "still": make_log(P("hold-still.csv"), params, tp.StillPath(0), 60, "TEST HOLD 0", seed=seed + 2, fmt=fmt),
        "step": make_log(P("teststep.csv"), params, tp.StillPath(0), 18, "TEST STEP", seed=seed + 3, fmt=fmt),
        "rev": make_log(P("testrev.csv"), params, tp.StillPath(0), 44, "TEST REV", seed=seed + 4, fmt=fmt),
        "wiggle": make_log(P("still-wiggle.csv"), params, tp.StillPath(0), 30, "TEST HOLD 0", seed=seed + 5,
                           fmt=fmt, wiggle=True),
    }


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "synthetic_M8"
    for k, p in make_m8_set(folder).items():
        print(k, p)
