"""M8 analysis: the six recordings -> the numbers the predictor (M9) and the simulator (M10) need.

    python3 host/analyze_m8.py results/M8/*.csv [--baud 115200] [--l-disp-ms 20] [--out rl/measured_m8.json]

Logs come from host/m8_record.py (target_screen.py + firmware TEST commands, exercises/m8). What each gives:

  latency  TEST HOLD 0, dot jumps +-amp every ~1.5 s (+-0.3 s jitter), --sync 40
             D_i = S_k - J_i : J = Mac flip time -> esp clock via PING; S = stamp of the first frame whose e is past halfway.
             D = L_disp + L0 + U, U ~ uniform[0, T_frame):  p5(D) - 0.05 T = L_disp + L0,  median(D) - T/2 = the same, cross-check.
  scale    TEST HOLD 0, slow sine, --sync 40:  e(S) = s * tan(phi(S - L) - beta) / tan(theta_h)
             phi = angle on the screen. Fit theta_h (half FOV), beta (boresight), s (must be +1: M6 e > 0 = left), L (= L0 + L_disp).
  still    TEST HOLD 0, dot still: centroid noise sigma_c, gyro drift, link drops, invalid-frame share.
  step     TEST STEP <amp>: command (logged, quantised) vs IMU pan, ESP clock only. Small amp: tau + dead time. Big amp: v_max.
  rev      TEST REV: stairs; final pan per stair, up vs down; ONE number W_rev (horizontal gap, median over cycles).
  poke     TEST HOLD 0 + hand pushes left/right: rest positions after release; W_poke (cross-check of W_rev, never subtracted).

S (frame stamp, esp_timer s) = t_us - frame_age_ms of the first SAMPLE that carries the frame (+-1 ms).
Everything that needs the Mac clock (latency, scale) refuses to run without PINGs.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from m8_sync import Run, fit_clock, BAUD_DEFAULT  # noqa: E402

RAD = math.pi / 180


# ================================================================= frames

def frames(run):
    """One entry per camera frame: stamp S (esp s), e, cx, valid. First sample that carries each stamp."""
    S, e, cx, ok = [], [], [], []
    t = run.t
    for i, s in enumerate(run.samples):
        age = s.get("frame_age_ms")
        if age is None:
            continue
        st = t[i] - age / 1000.0
        if S and abs(st - S[-1]) < 0.02:
            continue
        S.append(st)
        ok.append(bool(s["target_fresh"]) and s["cx"] is not None)
        e.append(s["e"] if ok[-1] else math.nan)
        cx.append(s["cx"] if s["cx"] is not None else math.nan)
    return np.array(S), np.array(e), np.array(cx), np.array(ok, dtype=bool)


def run_window(run):
    """Host-time window of the 'run' phase from the frame rows."""
    i = np.flatnonzero(run.fphase == "run")
    if len(i) < 2:
        raise ValueError(f"{run.path}: no 'run' frames")
    return run.ft[i[0]], run.ft[i[-1]]


def test_mask(run):
    return np.array([s["mode"] == "TEST" for s in run.samples], dtype=bool)


# ================================================================= 1 latency

def latency(run, clock, l_disp_s=0.020):
    S, e, cx, ok = frames(run)
    Sh = clock.esp_to_host(S)
    t0, t1 = run_window(run)
    j = np.flatnonzero((np.abs(np.diff(run.fb)) > 1.0) & (run.fphase[1:] == "run")) + 1
    J = run.ft[j]
    D, used = [], []
    for n, tj in enumerate(J):
        t_prev = J[n - 1] if n else t0 - 1.0
        t_next = J[n + 1] if n + 1 < len(J) else t1
        pre = ok & (Sh >= t_prev + 0.6) & (Sh <= tj - 0.15)
        post = ok & (Sh >= tj + 0.6) & (Sh <= t_next - 0.15)
        if pre.sum() < 2 or post.sum() < 2:
            continue
        e_pre, e_post = np.median(e[pre]), np.median(e[post])
        if abs(e_post - e_pre) < 0.05:
            continue
        half, sign = (e_pre + e_post) / 2, math.copysign(1, e_post - e_pre)
        cand = np.flatnonzero(ok & (Sh >= tj - 0.3) & (Sh <= tj + 0.6))
        for a, k in enumerate(cand):
            nxt_ok = a + 1 >= len(cand) or sign * (e[cand[a + 1]] - half) > 0
            if sign * (e[k] - half) > 0 and nxt_ok:
                D.append(Sh[k] - tj)
                used.append(n)
                break
    D = np.array(D)
    d = np.diff(S)
    T = float(np.median(d[(d > 0.05) & (d < 0.5)]))
    if len(D) < 5:
        raise ValueError(f"{run.path}: only {len(D)} usable jumps (need >= 5)")
    p5, med, mean = float(np.percentile(D, 5)), float(np.median(D)), float(D.mean())
    l0_p5 = p5 - 0.05 * T - l_disp_s
    l0_med = med - T / 2 - l_disp_s
    l0_mean = mean - T / 2 - l_disp_s          # primary: D is ~uniform over one frame period, the mean has sd T/sqrt(12 n) ~ 6 ms (p5: ~9, median: ~11)
    rng = np.random.default_rng(0)                                   # ~40 jumps vs a 135 ms frame period: say how sure
    boot = [b.mean() - T / 2 - l_disp_s for b in (rng.choice(D, len(D)) for _ in range(500))]
    return {"n_jumps": int(len(J)), "n_used": int(len(D)), "D_p5_ms": p5 * 1e3, "D_median_ms": med * 1e3,
            "D_mean_ms": mean * 1e3, "T_frame_ms": T * 1e3, "L_disp_ms": l_disp_s * 1e3,
            "L0_ms": l0_mean * 1e3, "L0_median_ms": l0_med * 1e3, "L0_p5_ms": l0_p5 * 1e3,
            "L0_ci90_ms": [float(np.percentile(boot, 5)) * 1e3, float(np.percentile(boot, 95)) * 1e3],
            "consistency_ms": (l0_med - l0_p5) * 1e3, "clock_rtt_ms": clock.rtt_min * 1e3,
            "clock_spread_ms": clock.spread * 1e3, "clock_drift_ppm": clock.drift_ppm}


# ================================================================= 2 scale / FOV / sign

def scale(run, clock, e_max=0.8):
    S, e, cx, ok = frames(run)
    t0, t1 = run_window(run)
    Sh = clock.esp_to_host(S)
    use = ok & (np.abs(e) < e_max) & (Sh >= t0 + 1.0) & (Sh <= t1)
    if use.sum() < 40:
        raise ValueError(f"{run.path}: only {int(use.sum())} usable frames for the FOV fit")
    Sh, e = Sh[use], e[use]

    def fit(Ls, betas):
        best = (math.inf,)
        for L in Ls:
            phi = run.fb[np.clip(np.searchsorted(run.ft, Sh - L, side="right") - 1, 0, len(run.fb) - 1)]   # on screen from its flip on (hold), like the latency test's J
            for s in (1, -1):
                a = s * np.tan((phi[None, :] - betas[:, None]) * RAD)             # (nbeta, N)
                u = (a * e).sum(1) / (a * a).sum(1)                                # 1 / tan(theta_h)
                sse = ((e - u[:, None] * a) ** 2).sum(1)
                sse = np.where(u > 0, sse, np.inf)
                b = int(np.argmin(sse))
                if sse[b] < best[0]:
                    best = (float(sse[b]), s, float(L), float(betas[b]), float(u[b]))
        return best

    best = fit(np.arange(-0.10, 0.35, 0.005), np.arange(-6, 6.001, 0.1))
    _, s, L, beta, _ = best
    best = fit(np.arange(L - 0.006, L + 0.0061, 0.001), np.arange(beta - 0.2, beta + 0.2001, 0.01))
    sse, s, L, beta, u = best
    if not math.isfinite(sse):
        raise ValueError(f"{run.path}: FOV fit found no positive scale")
    theta_h = math.degrees(math.atan(1 / u))
    return {"theta_h_deg": theta_h, "boresight_deg": beta, "e_sign": s, "L_fit_ms": L * 1e3,
            "rms_e": math.sqrt(sse / len(e)), "n": int(len(e))}


# ================================================================= 3 still

def still(run, theta_h_deg=None, skip_s=3.0):
    S, e, cx, ok = frames(run)
    m = test_mask(run)
    t = run.t
    keep = m & (t >= t[m][0] + skip_s) if m.any() else np.ones(len(t), bool)
    t_lo = t[keep][0]
    fr = ok & (S >= t_lo)
    sigma_c = float(np.nanstd(cx[fr]))
    out = {"sigma_c_px": sigma_c, "n_frames": int(fr.sum()),
           "invalid_frame_frac": float(1 - ok[S >= t_lo].mean()) if (S >= t_lo).any() else math.nan}
    if theta_h_deg:
        out["sigma_w_deg"] = math.degrees(math.atan(math.tan(theta_h_deg * RAD) * sigma_c / 79.5))
    pan, pv = run.col("pan"), run.col("pan_valid", bool)
    g = keep & pv
    if g.sum() > 50:
        out["drift_dpm"] = float(np.polyfit(t[g], pan[g], 1)[0] * 60)
    seq = run.col("seq", int)[keep]
    gaps = (np.diff(seq) & 0xFFFF)
    gaps = gaps[(gaps >= 2) & (gaps < 32768)]
    out["drop_rate"] = float((gaps - 1).sum() / max(len(seq), 1))
    return out


# ================================================================= 4 step

def _jumps(t, cmd, min_jump):
    d = np.diff(cmd)
    return np.flatnonzero(np.abs(d) >= min_jump) + 1


def step(run):
    cmd_line = run.command()
    amp = cmd_line[1] if cmd_line and cmd_line[0] == "STEP" and cmd_line[1] else None
    m = test_mask(run)
    t, cmd, pan = run.t[m], run.col("theta_cmd")[m], run.col("pan")[m]
    if amp is None:
        amp = float(np.nanmax(np.abs(cmd)))
    jj = _jumps(t, cmd, 1.5 * amp)                                            # real jumps are 2 amp; slew steps <= 1.5 deg
    rows, vmax, gains = [], [], []
    for n, j in enumerate(jj):
        tj = t[j]
        w0 = (t >= tj - 0.15) & (t < tj - 0.01)
        w1 = (t >= tj + 0.75) & (t < tj + 0.98)
        if w0.sum() < 5 or w1.sum() < 5 or t[-1] < tj + 1.0:
            continue
        pan0, plat = np.median(pan[w0]), np.median(pan[w1])
        dcmd = cmd[j] - cmd[j - 1]
        if abs(plat - pan0) < 0.3 * abs(dcmd) * 0.2:                            # servo did not move: skip
            continue
        gains.append((plat - pan0) / dcmd)
        w = (t >= tj - 0.02) & (t <= tj + 0.6)
        tt, y = t[w] - tj, (pan[w] - pan0) / (plat - pan0)
        k = 3
        v = (pan[w][k:] - pan[w][:-k]) / (tt[k:] - tt[:-k])                     # 3-sample slope (30 ms)
        vmax.append(float(np.max(np.abs(v))))
        td = np.arange(0.0, 0.2001, 0.002)[:, None, None]
        tau = np.arange(0.005, 0.4001, 0.002)[None, :, None]
        z = tt[None, None, :] - td
        model = np.where(z > 0, 1 - np.exp(-np.maximum(z, 0) / tau), 0.0)
        sse = ((y[None, None, :] - model) ** 2).sum(2)
        a, b = np.unravel_index(int(np.argmin(sse)), sse.shape)
        rows.append((float(td[a, 0, 0]), float(tau[0, b, 0])))
    if not rows:
        raise ValueError(f"{run.path}: no usable steps (did the servo move? pan_valid?)")
    return {"amp_deg": float(amp), "n_steps": len(rows), "t_dead_ms": float(np.median([r[0] for r in rows])) * 1e3,
            "tau_ms": float(np.median([r[1] for r in rows])) * 1e3, "v_max_dps": float(np.median(vmax)),
            "servo_gain": float(np.median(gains)),
            "tau_spread_ms": float(np.std([r[1] for r in rows])) * 1e3}


# ================================================================= 5 reversal dead zone

def rev(run, edge_deg=3.0):
    m = test_mask(run)
    t, cmd, pan = run.t[m], run.col("theta_cmd")[m], run.col("pan")[m]
    dwell = 0.8
    for _, line in run.sent:
        p = line.split()
        if p[:2] == ["TEST", "REV"] and len(p) > 2:
            dwell = int(p[2]) / 1000.0
    ch = np.flatnonzero((np.abs(np.diff(cmd)) > 0.1) & (np.abs(np.diff(cmd)) < 0.6)) + 1      # stair edges (0.25 +- quantisation)
    if len(ch) < 40:
        raise ValueError(f"{run.path}: only {len(ch)} stairs found")
    start = next((k for k, a in enumerate(ch) if abs(cmd[a] + 3.75) < 0.2), None)         # first stair: -4 -> -3.75
    if start is None:
        raise ValueError(f"{run.path}: no stair starts at -3.75 deg")
    ch = ch[start:]
    rows = []
    for n, (a, b) in enumerate(zip(ch[:-1], ch[1:])):
        if t[b] - t[a] < 0.7 * dwell or t[b] - t[a] > 1.5 * dwell:
            continue                                                      # an edge that is not a stair
        w = (t >= t[b] - 0.25 * dwell) & (t < t[b])
        if w.sum() < 5:
            continue
        rows.append((n // 64, 0 if n % 64 < 32 else 1, float(cmd[a]), float(np.median(pan[w])), float(t[a])))
    if len(rows) < 40:
        raise ValueError(f"{run.path}: only {len(rows)} complete stairs")
    rows = [r for r in rows if abs(r[2]) <= edge_deg]
    groups = sorted({(r[0], r[1]) for r in rows})
    X = np.zeros((len(rows), len(groups) + 2))
    y = np.array([r[3] for r in rows])
    for k, r in enumerate(rows):
        X[k, groups.index((r[0], r[1]))] = 1
        X[k, -2], X[k, -1] = r[2], r[4]                                   # command, time (gyro drift)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    g, drift = float(coef[-2]), float(coef[-1])
    if g < 0.3:
        raise ValueError(f"{run.path}: servo gain {g:.2f}: pan is not following the command")
    W = []
    for c in sorted({r[0] for r in rows}):
        if (c, 0) in groups and (c, 1) in groups:
            W.append((coef[groups.index((c, 1))] - coef[groups.index((c, 0))]) / g)
    if not W:
        raise ValueError(f"{run.path}: no complete up+down cycle")
    return {"W_rev_deg": float(np.median(W)), "W_rev_spread_deg": float(np.std(W)), "n_cycles": len(W),
            "servo_gain": g, "drift_dps": drift}


# ================================================================= 6 poke

def poke(run, window_s=0.8, rate_dps=1.0):
    m = test_mask(run)
    t, pan = run.t[m], run.col("pan")[m]
    ok = np.isfinite(pan)
    t, pan = t[ok], pan[ok]
    rest = []
    i = 0
    while i < len(t):
        j = np.searchsorted(t, t[i] + window_s)
        if j >= len(t):
            break
        w = pan[i:j]
        if (w.max() - w.min()) / window_s < rate_dps * 0.5 and (np.ptp(w) < 0.4):
            rest.append(float(np.median(w)))
            i = j
        else:
            i += 1
    if len(rest) < 6:
        raise ValueError(f"{run.path}: only {len(rest)} rest positions: push the turntable at least 5x each way")
    r = np.array(rest)
    mid = np.median(r)
    hi, lo = r[r > mid], r[r <= mid]
    return {"W_poke_deg": float(np.median(hi) - np.median(lo)), "n_rests": len(rest)}


# ================================================================= driver

def analyze(paths, baud=BAUD_DEFAULT, l_disp_ms=20.0, theta_h=None):
    runs = [Run(p) for p in paths]
    res, errors = {}, []
    resets = sum(len(r.resets) for r in runs)
    for r in runs:
        k = r.kind()
        if r.segments > 1 or r.resets:
            errors.append(f"{r.path}: board reset during the log ({len(r.resets)} RESET_REASON lines, "
                          f"{r.segments} segments): redo it")
            continue
        try:
            if k in ("latency", "scale"):
                clock = fit_clock(r, baud)
                res[k] = latency(r, clock, l_disp_ms / 1e3) if k == "latency" else scale(r, clock)
            elif k == "still":
                res[k] = still(r, theta_h or res.get("scale", {}).get("theta_h_deg"))
            elif k == "step":
                res.setdefault("step", []).append(step(r))
            elif k in ("rev", "poke"):
                res[k] = rev(r) if k == "rev" else poke(r)
            else:
                errors.append(f"{r.path}: unknown test (use labels latency/scale/still/step/rev/poke)")
        except (ValueError, SystemExit) as exc:
            errors.append(str(exc))
    res["reset_count"] = resets
    return res, errors


def flatten(res):
    """The measured.json keys of the M8 write-up (only those that were measured)."""
    f = {}
    lat, sc, st, sp = res.get("latency"), res.get("scale"), res.get("still"), res.get("step")
    if lat:
        f.update(L0_ms=lat["L0_ms"], L_disp_ms=lat["L_disp_ms"], T_frame_ms=lat["T_frame_ms"])
    if sc:
        f.update(theta_h_deg=sc["theta_h_deg"], boresight_deg=sc["boresight_deg"], e_sign=sc["e_sign"])
    if st:
        f.update({k: st[k] for k in ("sigma_c_px", "sigma_w_deg", "drift_dpm", "drop_rate") if k in st})
    if sp:
        small = min(sp, key=lambda r: r["amp_deg"])
        big = max(sp, key=lambda r: r["amp_deg"])
        f.update(tau_ms=small["tau_ms"], t_dead_ms=small["t_dead_ms"], v_max_dps=big["v_max_dps"],
                 servo_gain=float(np.median([r["servo_gain"] for r in sp])))
    if res.get("rev"):
        f.update(W_rev_deg=res["rev"]["W_rev_deg"])
    if res.get("poke"):
        f.update(W_poke_deg=res["poke"]["W_poke_deg"])
    f["reset_count"] = res["reset_count"]
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--baud", type=int, default=BAUD_DEFAULT, help="UART baud, for the ping serialisation skew")
    ap.add_argument("--l-disp-ms", type=float, default=20.0, help="monitor flip -> light (subtracted from L0)")
    ap.add_argument("--theta-h", type=float, help="half FOV (deg) for sigma_w if there is no scale log")
    ap.add_argument("--out", default=os.path.join("rl", "measured_m8.json"))
    a = ap.parse_args(argv)
    res, errors = analyze(a.logs, a.baud, a.l_disp_ms, a.theta_h)
    flat = flatten(res)
    for k, v in res.items():
        print(f"{k}: " + json.dumps(v, default=lambda x: round(float(x), 3)) if not isinstance(v, float) else f"{k}: {v}")
    for e in errors:
        print("PROBLEM:", e)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump({"measured": flat, "detail": res}, f, indent=2, default=float)
    print(f"{len(flat)} numbers -> {a.out}")
    return res, errors


if __name__ == "__main__":
    main()
