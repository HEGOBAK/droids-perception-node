"""Synthetic M8 logs (CSV in target_screen.py format) with planted parameters, for test_m8.py."""
import csv
import json
import math
import os

import numpy as np

import target_paths as tp

COLS = ["host_t", "trial_t", "phase", "kind", "bearing_deg", "x_px", "line"]
OFF = 1234.5            # esp_timer seconds minus host seconds at t = 0
DRIFT = 20e-6           # esp clock runs 20 ppm fast


def esp_of_host(h):
    return h + OFF + DRIFT * h


def host_of_esp(t):
    return (t - OFF) / (1 + DRIFT)


def write_log(path, meta, rows):
    rows.sort(key=lambda r: r[0])
    with open(path, "w", newline="") as f:
        f.write("# target_screen.py trial log\n# meta=" + json.dumps(meta) + "\n")
        w = csv.writer(f)
        w.writerow(COLS)
        for r in rows:
            w.writerow([f"{r[0]:.6f}", "0", r[1], r[2], f"{r[3]:.4f}", "0", r[4]])


def frame_rows(path_obj, t_run0, dur, countdown=3.0, hold=2.0, fps=60):
    rows = []
    for h in np.arange(0.0, t_run0 + dur + hold, 1 / fps):
        t = h - t_run0
        phase = "countdown" if t < 0 else "run" if t < dur else "done"
        b = float(path_obj.bearing(min(max(t, 0), dur)))
        rows.append((h, phase, "frame", b, ""))
    return rows


def sample_line(seq, t_esp, cx, age_ms, e, cmd, pan, mode, fresh, new=False, valid=True):
    d = {"kind": "sample", "seq": seq & 0xFFFF, "t_us": int(t_esp * 1e6) & 0xFFFFFFFF, "time_s": t_esp,
         "cx": cx, "frame_age_ms": age_ms, "e": e, "theta_cmd": cmd, "pan": pan, "I": 0.0, "mode": mode,
         "flags": 0, "new_segment": new, "target_valid": cx is not None, "target_fresh": fresh,
         "pan_valid": valid, "pan_sat": False, "dropped": False}
    return json.dumps(d)


def ping_rows(t_start, n0, count, baud=115200, fwd_extra=(0.0004, 0.004), back_extra=(0.0008, 0.012), seed=0):
    """PING n at host time T1 -> PONG n t_esp. One-way USB/queue delays random; the serial byte time is real."""
    rng = np.random.default_rng(seed)
    rows = []
    for k in range(count):
        T1 = t_start + 0.03 * k
        line = f"PING {n0 + k}"
        ser_f = (len(line) + 1) * 10 / baud
        f = ser_f + rng.uniform(*fwd_extra)
        t_esp = esp_of_host(T1 + f)
        pong = f"PONG {n0 + k} {int(round(t_esp * 1e6))}"
        ser_b = (6 + len(pong)) * 10 / baud
        T4 = T1 + f + ser_b + rng.uniform(*back_extra)
        rows.append((T1, "countdown", "sent", math.nan, line))
        rows.append((T4, "countdown", "serial", math.nan, pong))
    return rows


def camera_log(path, kind, L0=0.040, L_disp=0.020, T=0.135, theta_h=28.0, beta=1.2, sign=1, dur=60.0,
               amp=5.0, seed=1, sigma_cx=0.4):
    """kind latency (jitter step) or scale (sine). Servo held at 0, pan = 0."""
    rng = np.random.default_rng(seed)
    t_run0 = 4.0
    po = tp.StepPath(amp, 1.5, 0.0, 0.3, seed) if kind == "latency" else tp.SinePath(20.0, 0.2)
    rows = frame_rows(po, t_run0, dur)
    fh = np.array([r[0] for r in rows])
    fb = np.array([r[3] for r in rows])

    def phi(h_light):          # bearing the screen shows at host time h_light (flip + L_disp already removed)
        i = np.searchsorted(fh, h_light, side="right") - 1
        return fb[max(i, 0)]

    rows += ping_rows(0.5, 0, 40, seed=seed)
    rows += ping_rows(t_run0 + dur + 0.2, 1000, 40, seed=seed + 1)
    th = math.tan(math.radians(theta_h))
    tick, seq = 0.01, 0
    S_h = 0.3
    frames = []                                        # (S host, avail host, e, cx)
    while S_h < t_run0 + dur + 1.5:
        t_exp = S_h - L0
        ang = phi(t_exp - L_disp)
        e = sign * math.tan(math.radians(ang - beta)) / th
        e += rng.normal(0, sigma_cx / 79.5)
        frames.append((S_h, S_h + 0.045, e, 79.5 + 79.5 * e))
        S_h += T + rng.normal(0, 0.0004)
    fi = 0
    h = 0.0
    cur = None
    while h < t_run0 + dur + 2.0:
        while fi < len(frames) and frames[fi][1] <= h:
            cur, fi = frames[fi], fi + 1
        t_esp = esp_of_host(h)
        if cur:
            S_e = esp_of_host(cur[0])
            age = int((t_esp - S_e) * 1000)
            line = sample_line(seq, t_esp, cur[3], age, cur[2], 0.0, 0.0, "TEST", abs(cur[2]) < 1.5)
        else:
            line = sample_line(seq, t_esp, None, None, 0.0, 0.0, 0.0, "TEST", False)
        rows.append((h + 0.004, "run", "serial", math.nan, line))
        seq += 1
        h += tick
    meta = {"path": po.params, "label": kind, "sync": 40}
    rows.append((0.1, "countdown", "sent", math.nan, "TEST HOLD 0"))
    write_log(path, meta, rows)


class Servo:
    """command -> pan: play (backlash W) -> dead time -> first order lag with a speed limit; gyro drift."""

    def __init__(self, W=1.0, td=0.020, tau=0.060, vmax=300.0, gain=0.95, dt=0.01, drift=0.0):
        self.W, self.td, self.tau, self.vmax, self.gain, self.dt, self.drift = W, td, tau, vmax, gain, dt, drift
        self.buf = []
        self.play, self.pan, self.t = 0.0, 0.0, 0.0

    def step(self, cmd):
        w = self.W / 2
        if cmd - self.play > w:
            self.play = cmd - w
        elif cmd - self.play < -w:
            self.play = cmd + w
        self.buf.append(self.play)
        n = int(round(self.td / self.dt))
        tgt = self.gain * (self.buf[-1 - n] if len(self.buf) > n else 0.0)
        v = (tgt - self.pan) / self.tau
        v = max(-self.vmax, min(self.vmax, v))
        self.pan += v * self.dt
        self.t += self.dt
        return self.pan + self.drift * self.t


def open_loop_log(path, kind, cmds, servo, label, send, dt=0.01, seed=3, noise=0.03):
    """cmds: list of command angles, one per tick (what the firmware would log)."""
    rng = np.random.default_rng(seed)
    rows, t0 = [], 10.0
    for i, c in enumerate(cmds):
        pan = servo.step(c) + rng.normal(0, noise)
        line = sample_line(i, t0 + i * dt, None, None, 0.0, round(c, 2), round(pan, 2), "TEST", False)
        rows.append((1.0 + i * dt, "run", "serial", math.nan, line))
    rows.append((0.5, "countdown", "sent", math.nan, send))
    rows += [(1.0 + k * 0.016, "run", "frame", 0.0, "") for k in range(10)]
    write_log(path, {"path": {"path": "still"}, "label": label}, rows)
