"""M6 tracking analysis: ground-truth error = target bearing − measured pan angle.

Usage:
    python3 host/analyze_tracking.py results/M6/sine-PID-*.csv
    python3 host/analyze_tracking.py LOG.csv --pan pan --valid-col pan_valid --skip 2

Input: a log written by target_screen.py ("frame" rows = what the screen showed and when,
"serial" rows = every line the ESP32 sent, stamped with the host time it ARRIVED).
Output per file: RMS / mean / p95 |error| / max, % valid rows, the best-fit tracking delay,
and a plot figures/M6/<name>.png (bearing + pan vs time, error vs time, pan vs bearing).

------------------------------------------------------------------------------- TIME ALIGNMENT
The pan value in a LOG row belongs to the moment the ESP32 control tick ran (device time,
column time_s). It reaches the Mac LATER: logger queue → printf → USB (1 ms polling) → macOS →
our reader thread. That delay is a few ms usually, but sometimes tens of ms (rows come in bursts).
If we used the arrival time, every row would be compared with a target position that is "too new".

So we convert device time into host time:  host_t ≈ device_t + offset + delay,  delay ≥ 0.
The rows with the SMALLEST (host_t − device_t) are the ones that had (almost) no delay, so the
lower envelope of (host_t − device_t) is the offset. The two clocks also drift a little
(crystals differ by ~10-50 ppm ≈ 1-3 ms per minute), so we take the minimum in 2 s chunks and fit
a straight line through those minima. Then for each row we look up the bearing that was on the
screen at  device_t + offset(device_t).
The screen itself shows a frame a little after flip() (LCD scan-out, ~5-20 ms, unknown): use
--display-lag-ms if you have measured it; otherwise it is simply part of the measured delay.
-------------------------------------------------------------------------------
"""
import argparse
import csv
import io
import json
import math
import os

import numpy as np

M5_COLUMNS = "time_s,dt_ms,fresh,age_ms,cx,e,I,theta_track,yaw,theta_stab,theta,clamped,imu_valid".split(",")
CHUNK_S = 2.0               # clock-offset fit: one minimum per chunk


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("logs", nargs="+")
    p.add_argument("--pan", default="pan", help="column with the measured pan angle (deg)")
    p.add_argument("--time-col", default="time_s", help="device time column (s); 'none' = use arrival time")
    p.add_argument("--valid-col", help="optional 0/1 column, e.g. imu_valid or fresh; 0 rows count as invalid")
    p.add_argument("--columns", help="comma-separated LOG column names if the log has no 'LOG Header:' line")
    p.add_argument("--prefix", default="LOG,", help="data lines start with this")
    p.add_argument("--pan-sign", type=float, default=1.0, help="-1 if the pan angle has the opposite sign")
    p.add_argument("--pan-offset", type=float, default=0.0, help="added to pan (deg), e.g. IMU zero ≠ screen 0°")
    p.add_argument("--skip", type=float, default=0.0, help="ignore the first SKIP s of the run")
    p.add_argument("--display-lag-ms", type=float, default=0.0, help="flip → light on the glass")
    p.add_argument("--no-plot", action="store_true")
    p.add_argument("--fig-dir", default=os.path.join("figures", "M6"))
    return p.parse_args(argv)


# ================================================================= reading

def read_log(path):
    """Returns (meta dict, list of row dicts). Header lines start with '#'."""
    meta, body = {}, []
    with open(path, newline="") as f:
        for line in f:
            if line.startswith("# meta="):
                meta = json.loads(line[len("# meta="):])
            elif not line.startswith("#"):
                body.append(line)
    return meta, list(csv.DictReader(io.StringIO("".join(body))))


def frames_of(rows, display_lag_s=0.0):
    """Arrays (t, bearing, phase) of the frame rows: bearing[i] is on screen from t[i] on."""
    fr = [r for r in rows if r["kind"] == "frame"]
    t = np.array([float(r["host_t"]) for r in fr]) + display_lag_s
    return t, np.array([float(r["bearing_deg"]) for r in fr]), np.array([r["phase"] for r in fr])


def find_columns(rows, given):
    """Column names: --columns, else the last 'LOG Header:' line seen, else the M5 layout."""
    if given:
        return given.split(",")
    for r in reversed(rows):
        if r["kind"] == "serial" and r["line"].startswith("LOG Header:"):
            return [c.strip() for c in r["line"].split(":", 1)[1].split(",")]
    return M5_COLUMNS


def device_rows(rows, columns, prefix):
    """Turn serial rows into dicts {column: float} + '_host_t'. Text 'LOG,...' or JSON frames."""
    out = []
    for r in rows:
        if r["kind"] != "serial":
            continue
        line = r["line"]
        if line.startswith("LOG: "):                    # older firmware style, as in analyze_m5.py
            line = "LOG," + line[5:]
        if line.startswith(prefix):
            fields = line[len(prefix):].split(",")
            d = {c: to_float(v) for c, v in zip(columns, fields)}
        elif line.startswith("{"):                      # decoded binary frame (telemetry.py)
            frame = json.loads(line)
            if frame.get("kind", "sample") != "sample":
                continue                                # e.g. kind=obs (RL debug frames): no pan
            d = {k: to_float(v) for k, v in frame.items()}
        else:
            continue                                    # boot text, TIMING lines, ...
        d["_host_t"] = float(r["host_t"])
        out.append(d)
    return out


def to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def column(drows, name):
    if drows and name not in drows[0]:
        raise SystemExit(f"no column {name!r}; columns are {sorted(k for k in drows[0] if k != '_host_t')}"
                         " (use --pan / --time-col / --columns)")
    return np.array([d.get(name, float("nan")) for d in drows])


# ================================================================= time alignment

def clock_fit(device_t, host_t):
    """Fit host_t ≈ a + b·device_t through the per-chunk minima of (host_t − device_t).
    Returns a function device_t → host_t. See the explanation at the top of the file."""
    diff = host_t - device_t
    chunk = np.floor((device_t - device_t[0]) / CHUNK_S)
    xs, ys = [], []
    for c in np.unique(chunk):
        i = np.flatnonzero(chunk == c)
        j = i[np.argmin(diff[i])]                       # least-delayed row of this chunk
        xs.append(device_t[j])
        ys.append(diff[j])
    if len(xs) >= 3:
        slope, offset = np.polyfit(xs, ys, 1)           # offset drifts linearly
    else:
        slope, offset = 0.0, min(ys)                    # short log: constant offset
    return lambda t: t + offset + slope * t


def bearing_at(frame_t, frame_b, query_t):
    """Bearing on the screen at each query time (the last frame flipped before it)."""
    i = np.searchsorted(frame_t, query_t, side="right") - 1
    b = frame_b[np.clip(i, 0, len(frame_b) - 1)]
    return np.where(i >= 0, b, np.nan)


# ================================================================= metrics

def aligned_log(path, a):
    """Every ESP32 row of one log on the host clock: t, pan, valid, and the screen phase/bearing then."""
    meta, rows = read_log(path)
    ft, fb, fphase = frames_of(rows, a.display_lag_ms / 1000)
    run = ft[fphase == "run"]
    if len(run) < 2:
        raise SystemExit(f"{path}: no 'run' frames")
    drows = device_rows(rows, find_columns(rows, a.columns), a.prefix)
    if not drows:
        raise SystemExit(f"{path}: no {a.prefix!r} rows from the ESP32")
    host_t = column(drows, "_host_t")
    device_t = host_t if a.time_col == "none" else column(drows, a.time_col)
    t = host_t if a.time_col == "none" else clock_fit(device_t, host_t)(device_t)
    pan = a.pan_sign * column(drows, a.pan) + a.pan_offset
    valid = np.isfinite(pan)
    if a.valid_col:
        valid &= column(drows, a.valid_col) == 1
    i = np.clip(np.searchsorted(ft, t, side="right") - 1, 0, len(ft) - 1)
    return {"meta": meta, "t": t, "host_t": host_t, "device_t": device_t, "pan": pan, "valid": valid,
            "phase": fphase[i], "truth": bearing_at(ft, fb, t), "frames": (ft, fb, run[0]),
            "run": (run[0], run[-1] + np.median(np.diff(run)))}


def tracking_error(path, a, pan_fix=None):
    """All the numbers for one log. Returns a dict with arrays (for plots) and metrics.
    pan_fix(log) -> corrected pan array (optional, e.g. IMU drift removal in analyze_trials.py)."""
    log = aligned_log(path, a)
    pan_all = log["pan"] if pan_fix is None else pan_fix(log)
    run0, run1 = log["run"]
    keep = (log["t"] >= run0 + a.skip) & (log["t"] <= run1)
    t, pan, valid, truth = log["t"][keep], pan_all[keep], log["valid"][keep], log["truth"][keep]
    err = truth - pan
    return {"meta": log["meta"], "t": t - run0, "truth": truth, "pan": pan, "err": err, "valid": valid,
            "delay_ms": (log["host_t"][keep] - t) * 1000, "device_t": log["device_t"][keep],
            "frames": log["frames"], **metrics(err, valid, t)}


def metrics(err, valid, t):
    e = err[valid]
    n = len(err)
    if len(e) == 0:
        return {"n": n, "valid_pct": 0.0, "rms": math.nan, "mean": math.nan, "p95": math.nan, "max": math.nan}
    return {"n": n, "valid_pct": 100.0 * len(e) / n if n else 0.0,
            "rate_hz": (n - 1) / (t[-1] - t[0]) if n > 1 else math.nan,
            "rms": float(np.sqrt(np.mean(e ** 2))), "mean": float(np.mean(e)),
            "p95": float(np.percentile(np.abs(e), 95)), "max": float(np.max(np.abs(e)))}


def best_delay(r, max_ms=1000, step_ms=5):
    """Which delay d makes  pan(t) ≈ bearing(t − d)  best? = how far the robot lags behind
    (camera latency + control + servo). Returns (d_ms, RMS error at that d)."""
    ft, fb, t_run0 = r["frames"]
    t = r["t"][r["valid"]] + t_run0
    pan = r["pan"][r["valid"]]
    best = (0, math.inf)
    for d in range(0, max_ms + 1, step_ms):
        e = bearing_at(ft, fb, t - d / 1000) - pan
        rms = float(np.sqrt(np.nanmean(e ** 2)))
        if rms < best[1]:
            best = (d, rms)
    return best


# ================================================================= output

def plot(path, r, fig_dir):
    import matplotlib
    matplotlib.use("Agg")                               # save to file, no window
    import matplotlib.pyplot as plt
    name = os.path.splitext(os.path.basename(path))[0]
    os.makedirs(fig_dir, exist_ok=True)
    out = os.path.join(fig_dir, name + ".png")
    v = r["valid"]
    fig = plt.figure(figsize=(10, 8))
    ax1 = fig.add_subplot(3, 1, 1)
    ax1.plot(r["t"], r["truth"], label="target bearing", color="tab:red")
    ax1.plot(r["t"][v], r["pan"][v], label="pan", color="tab:blue")
    ax1.set_ylabel("angle (°)")
    ax1.legend(loc="upper right")
    ax2 = fig.add_subplot(3, 1, 2, sharex=ax1)
    ax2.plot(r["t"][v], r["err"][v], color="tab:purple")
    ax2.axhline(0, color="grey", lw=0.8)
    ax2.set_ylabel("error = bearing − pan (°)")
    ax2.set_xlabel("time since run start (s)")
    ax3 = fig.add_subplot(3, 2, 5)
    ax3.scatter(r["truth"][v], r["pan"][v], s=3, alpha=0.4)
    lim = np.nanmax(np.abs(np.concatenate([r["truth"], r["pan"][v]]))) + 1
    ax3.plot([-lim, lim], [-lim, lim], color="grey", lw=0.8)  # perfect tracking line
    ax3.set_xlabel("target bearing (°)")
    ax3.set_ylabel("pan (°)")
    for ax in (ax1, ax2, ax3):
        ax.grid(True, alpha=0.3)
    fig.suptitle(f"{name}: RMS {r['rms']:.2f}°, p95 {r['p95']:.2f}°, valid {r['valid_pct']:.0f}%")
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def report(path, r, delay):
    m = r["meta"]
    print(f"== {path}")
    print(f"  path {m.get('path')}  mode {m.get('mode')}  D {m.get('distance_mm')} mm")
    print(f"  rows {r['n']} ({r.get('rate_hz', math.nan):.1f} Hz), valid {r['valid_pct']:.1f}%")
    print(f"  error: RMS {r['rms']:.3f}°  mean {r['mean']:+.3f}°  p95 |e| {r['p95']:.3f}°  max {r['max']:.3f}°")
    d = r["delay_ms"]
    print(f"  USB/log delay after alignment: median {np.median(d):.1f} ms, p95 {np.percentile(d, 95):.1f} ms")
    print(f"  best-fit tracking delay {delay[0]} ms (RMS {delay[1]:.3f}° if that delay were removed)")


def main(argv=None):
    a = parse_args(argv)
    results = {}
    for path in a.logs:
        r = tracking_error(path, a)
        delay = best_delay(r)
        report(path, r, delay)
        if not a.no_plot:
            print(f"  plot → {plot(path, r, a.fig_dir)}")
        results[path] = dict(r, best_delay_ms=delay[0])
    return results


if __name__ == "__main__":
    main()
