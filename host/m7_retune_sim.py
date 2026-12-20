"""M7 re-tune: closed-loop model of firmware/main/exercises/m7/control.c with the M8 measured numbers.
Compares STABILIZE (base_est = pan - last_theta) on/off and a (KP, KI) grid. Prints short metrics.

    .venv/bin/python host/m7_retune_sim.py
"""
import numpy as np

DT = 0.02
TH = 22.28          # half-FOV, deg
L0 = 0.065          # capture -> result available, s
TF = 0.135          # frame period, s
DEAD = 0.066        # servo dead time, s
TAU = 0.008
GAIN = 0.93         # servo step gain (0.87 at 5 deg)
W = 1.0             # play (deadband) width, deg
LIM = 20.0
MAXSTEP = 3.0


def path(kind, T, seed=1):
    t = np.arange(0, T, DT)
    if kind == "sine":
        return t, 15 * np.sin(2 * np.pi * 0.25 * t)
    if kind == "still":
        return t, np.full_like(t, 10.0)
    r = np.random.RandomState(seed)               # band-limited random, <=40 deg/s, +-20
    b = np.zeros_like(t)
    for f in np.arange(0.05, 0.5, 0.05):
        b += r.randn() * np.sin(2 * np.pi * f * t + r.rand() * 6.28) / (1 + f * 6)
    b *= 14 / np.max(np.abs(b))
    return t, b


def run(kp, ki, stab, kind, T=40, sensor_sign=-1.0, true_sign=-1.0, seed=1):
    t, b = path(kind, T, seed)
    n = len(t)
    nd = int(round(DEAD / DT))
    cmd_hist = np.zeros(n + nd + 2)
    out = 0.0
    pan = 0.0
    pan_hist = np.zeros(n)
    last_theta = 0.0; I = 0.0; track = 0.0; base_est = 0.0
    obs = None                                     # (available_time, e, valid)
    pending = []
    next_frame = 0.0
    clampn = 0
    thetas = np.zeros(n)
    for k in range(n):
        tk = t[k]
        # camera: capture at frame times, result available L0 later
        while next_frame <= tk:
            idx = min(n - 1, int(next_frame / DT))
            err = b[idx] - pan_hist[max(0, idx - 1)]
            e = -err / TH
            pending.append((next_frame + L0, e, abs(e) <= 1.0))
            next_frame += TF
        while pending and pending[0][0] <= tk:
            obs = pending.pop(0)
        # IMU: pan (zeroed), sign applied: the sensor sign decides if it is the true pan
        pan_meas = pan
        if obs is not None and obs[2] and tk - (obs[0] - L0) < 0.2:
            e = obs[1]
            I_try = I + e * DT
            if abs(kp * e + ki * I_try) < LIM:
                I = I_try
            track = -(kp * e + ki * I)
        if stab:
            base_est = float(np.clip(pan_meas - last_theta, -10, 10))
        else:
            base_est = 0.0
        theta = float(np.clip(track - base_est, -LIM, LIM))
        clamped = abs(track - base_est) >= LIM
        theta = float(np.clip(theta, last_theta - MAXSTEP, last_theta + MAXSTEP))
        clampn += clamped
        thetas[k] = theta
        last_theta = theta
        cmd_hist[k + nd] = theta
        # plant: dead time, play, gain, first order
        c = cmd_hist[k] * GAIN
        if c > out + W / 2: tgt = c - W / 2
        elif c < out - W / 2: tgt = c + W / 2
        else: tgt = out
        out = out + (tgt - out) * (1 - np.exp(-DT / TAU))
        pan = out
        pan_hist[k] = pan
    s = t > 5
    e_deg = (b - pan_hist)[s]
    return dict(rms=float(np.sqrt(np.mean(e_deg ** 2))), clamp=100 * clampn / n,
                span=float(np.ptp(pan_hist[s])), drift=float(np.mean(e_deg)))


if __name__ == "__main__":
    print("STABILIZE on, current KP=KI=10 (sign fixed):", {k: round(float(v), 2) for k, v in run(10, 10, True, "sine").items()})
    print("STABILIZE off grid: sine rms | random rms | still(10 deg) span (limit-cycle check) | max still rms")
    best = []
    for kp in (5, 10, 15, 20, 30):
        for ki in (40, 60, 90, 120, 160, 220):
            a = run(kp, ki, False, "sine"); r = np.mean([run(kp, ki, False, "random", seed=s)["rms"] for s in (1, 2, 3)])
            st = run(kp, ki, False, "still", T=40)
            ok = st["span"] < 3.0
            best.append((a["rms"] + r, kp, ki, a["rms"], r, st["span"], ok))
            print(f"KP {kp:3d} KI {ki:3d} | {a['rms']:5.2f} | {r:5.2f} | {st['span']:5.1f} {'OK' if ok else 'LIMIT-CYCLE'}")
    best = [b for b in best if b[6]]
    best.sort()
    print("best stable:", best[:3])
