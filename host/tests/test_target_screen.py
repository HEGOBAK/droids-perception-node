"""pytest tests for target_screen.py / analyze_tracking.py (no hardware, no real display).

Run:  cd host && python3 -m pytest -q tests
"""
import csv
import io
import math
import os
import re
import subprocess
import sys
import time

import numpy as np
import pytest

import analyze_tracking as at
import serial_link as sl
import target_paths as tp
from fake_esp32 import FakeEsp32

HOST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ================================================================= paths + geometry

def test_geometry_round_trip_and_sign():
    g = tp.Geometry(1470, 5.0, 220.0)
    assert g.bearing_to_x(0) == pytest.approx(735)
    assert g.bearing_to_x(10) < 735                     # + bearing = left = smaller x
    x = g.bearing_to_x(np.array([-25, -3, 0, 7, 25]))
    assert g.x_to_bearing(x) == pytest.approx([-25, -3, 0, 7, 25])
    # 220 mm * tan(45°) = 220 mm = 1100 units
    assert tp.Geometry(3000, 5.0, 220.0).bearing_to_x(45) == pytest.approx(1500 - 1100)


def test_paths_fit_on_screen():
    g = tp.Geometry(1470, 5.0, 220.0, dot_diameter_mm=30)
    limit = g.max_bearing()
    t = np.arange(0, 60, 1 / 60)
    for kind in ["still", "sine", "step", "random"]:
        path, _ = tp.make_path(kind, limit, bearing=5, amp=80, seed=3)
        x = g.bearing_to_x(path.bearing(t))
        assert np.all(x - g.radius_px >= 0) and np.all(x + g.radius_px <= 1470), kind


def test_step_and_sine_values():
    s = tp.StepPath(10, 2.0)
    assert list(s.bearing([0, 1.9, 2.0, 3.9, 4.0])) == [10, 10, -10, -10, 10]
    assert tp.SinePath(20, 0.25).bearing(1.0) == pytest.approx(20)


def test_random_path_is_seeded_and_bounded():
    a, b = tp.RandomPath(20, 30, seed=42), tp.RandomPath(20, 30, seed=42)
    t = np.arange(0, 300, 0.001)
    ya = a.bearing(t)
    assert np.array_equal(ya, b.bearing(t))            # same seed → same path
    assert not np.array_equal(ya, tp.RandomPath(20, 30, seed=43).bearing(t))
    assert np.max(np.abs(ya)) <= 20 + 1e-9
    assert np.max(np.abs(np.diff(ya))) / 0.001 <= 30 + 0.01   # max rate respected


def test_text_parser_handles_split_chunks():
    p = sl.TextLineParser()
    assert p.feed(b"LOG,1,") == []
    assert p.feed(b"2\r\nLOG,3,4\nhal") == ["LOG,1,2", "LOG,3,4"]
    assert p.feed(b"f\n") == ["half"]


def test_function_parser_adapter():
    def parse(buf):                                     # toy binary format: 2-byte frames
        n = len(buf) // 2 * 2
        return [{"a": buf[i], "b": buf[i + 1]} for i in range(0, n, 2)], n
    p = sl.FunctionParser(parse)
    assert p.feed(b"\x01\x02\x03") == [{"a": 1, "b": 2}]
    assert p.feed(b"\x04") == [{"a": 3, "b": 4}]


# ================================================================= analysis on a synthetic log

def write_synthetic_log(path, amp=20.0, freq=0.25, lag=0.1, offset=5000.0, seed=0):
    """Frames at 1 kHz (so frame steps are negligible), pan(t) = bearing(t - lag) exactly,
    device rows at 50 Hz arriving with random delays (some ~0). Expected RMS is analytic."""
    rng = np.random.default_rng(seed)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(sl.COLUMNS)
    rows = []
    for t in np.arange(-1.0, 21.0, 0.001):
        phase = "run" if 0 <= t < 20 else "done" if t >= 20 else "countdown"
        rows.append((100 + t, ["%.6f" % (100 + t), t, phase, "frame", amp * math.sin(2 * math.pi * freq * max(t, 0)), 0, ""]))
    for k, t in enumerate(np.arange(0, 20, 0.02)):
        pan = amp * math.sin(2 * math.pi * freq * max(t - lag, 0))
        delay = 0.0005 if k % 37 == 0 else rng.uniform(0.001, 0.04)
        host = 100 + t + delay
        rows.append((host, ["%.6f" % host, t, "run", "serial", 0, 0, f"LOG,{t + offset:.4f},1,{pan:.4f},1"]))
    rows.append((99.0, ["99.0", -1, "setup", "serial", 0, 0, "LOG Header: time_s,fresh,pan,imu_valid"]))
    for _, r in sorted(rows, key=lambda x: x[0]):
        w.writerow(r)
    with open(path, "w") as f:
        f.write("# meta={}\n" + out.getvalue())


def test_analysis_matches_analytic_rms(tmp_path):
    p = tmp_path / "syn.csv"
    amp, freq, lag = 20.0, 0.25, 0.1
    write_synthetic_log(p, amp, freq, lag)
    r = at.tracking_error(str(p), at.parse_args([str(p), "--skip", "4"]))    # 4..20 s = 4 whole periods
    expected = amp * 2 * abs(math.sin(math.pi * freq * lag)) / math.sqrt(2)   # RMS of sin(wt)-sin(w(t-d))
    assert r["rms"] == pytest.approx(expected, rel=0.01)
    assert r["valid_pct"] == 100.0
    assert abs(r["mean"]) < 0.05
    assert at.best_delay(r)[0] == pytest.approx(100, abs=5)
    # without clock alignment (arrival time) the numbers are off: shows why we align
    naive = at.tracking_error(str(p), at.parse_args([str(p), "--skip", "4", "--time-col", "none"]))
    assert abs(naive["rms"] - expected) > 5 * abs(r["rms"] - expected)


def test_clock_fit_recovers_offset_and_drift():
    dev = np.arange(0, 60, 0.02)
    true_host = 7.0 + dev * (1 + 50e-6)
    rng = np.random.default_rng(1)
    delay = rng.uniform(0.0, 0.03, dev.size)
    delay[::50] = 0.0                                   # one undelayed row per second
    to_host = at.clock_fit(dev, true_host + delay)
    assert np.max(np.abs(to_host(dev) - true_host)) < 0.0005


# ================================================================= end-to-end: display + fake ESP32

def run_app_with_fake(tmp_path, monkeypatch, extra_args, **fake_kw):
    """Run the real target_screen in-process (dummy video) against a FakeEsp32 on a pty."""
    import target_screen as ts
    displays = []

    class SpyDisplay(sl.DisplayState):                 # lets the fake 'camera' see the screen
        def __init__(self):
            super().__init__()
            displays.append(self)
    monkeypatch.setattr(sl, "DisplayState", SpyDisplay)
    fake = FakeEsp32(lambda: displays[0].get()[0] if displays else float("nan"), **fake_kw)
    fake.start()
    out = tmp_path / "trial.csv"
    args = ts.parse_args(["--dry-run", "-D", "220", "--px-per-mm", "5", "--countdown", "0.5",
                          "--hold", "0.3", "--mode", "PID", "--port", fake.port,
                          "--out", str(out)] + extra_args)
    args.autostart, args.distance_mm = True, 220
    pygame, screen, vsync_ok = ts.open_display(args)
    app = ts.run(args, pygame, screen, vsync_ok, ts.setup_calibration(args))
    time.sleep(0.1)
    fake.stop()
    return app, fake, out


def test_end_to_end_sine(tmp_path, monkeypatch, capsys):
    app, fake, out = run_app_with_fake(tmp_path, monkeypatch,
                                       ["--path", "sine", "--amp", "20", "--freq", "0.3", "--duration", "6",
                                        "--send", "TEST HOLD 0", "--send", "TEST STEP"])
    assert b"MODE PID\nTEST HOLD 0\nTEST STEP\n" in fake.received      # MODE first, then --send in order
    meta, rows = at.read_log(str(out))
    assert meta["path"]["path"] == "sine" and meta["mode"] == "PID"
    assert [r["line"] for r in rows if r["kind"] == "sent"] == ["MODE PID", "TEST HOLD 0", "TEST STEP"]
    kinds = [r["kind"] for r in rows]
    assert kinds.count("frame") > 0.9 * 60 * 6.8
    assert kinds.count("serial") > 0.9 * 50 * 6.8

    r = at.tracking_error(str(out), at.parse_args([str(out), "--skip", "1"]))
    exp_rms = math.sqrt(np.mean(np.square(select_window(fake, r))))
    print(f"\nsine: analysis RMS {r['rms']:.3f}°, fake truth RMS {exp_rms:.3f}°, "
          f"p95 {r['p95']:.3f}°, valid {r['valid_pct']:.1f}%, best delay {at.best_delay(r)[0]} ms")
    assert r["valid_pct"] == 100.0
    assert r["rms"] == pytest.approx(exp_rms, rel=0.03, abs=0.05)
    assert 49.5 <= r["rate_hz"] <= 50.5
    check_frame_rate(app)


def select_window(fake, r):
    """The fake's own true errors, for exactly the rows the analysis kept (matched by device time)."""
    truth = {round(t, 4): b - p for t, b, p in fake.truth}
    errors = np.array([truth[round(t, 4)] for t in r["device_t"]])
    assert len(errors) == r["n"]
    return errors


def check_frame_rate(app):
    s = app.stats.summary()
    print(f"frame loop: {s['fps']:.2f} fps, dt p95 {s['dt_p95_ms']:.2f} ms, max {s['dt_max_ms']:.2f} ms, "
          f"missed {s['missed']}, draw work mean {s['work_mean_ms']:.3f} ms max {s['work_max_ms']:.3f} ms")
    assert 57 <= s["fps"] <= 63
    assert s["missed"] <= 0.02 * s["frames"]
    assert s["work_mean_ms"] < 8                        # lots of headroom in a 16.7 ms frame


def test_end_to_end_step_latency(tmp_path, monkeypatch):
    """Pure camera delay of 150 ms and a fast servo: best-fit delay should be ~150 ms + ~1 tick."""
    app, fake, out = run_app_with_fake(tmp_path, monkeypatch,
                                       ["--path", "step", "--amp", "15", "--period", "1.0", "--duration", "5"],
                                       latency_s=0.15, tau_s=0.02)
    r = at.tracking_error(str(out), at.parse_args([str(out)]))
    d = at.best_delay(r)[0]
    print(f"\nstep: best-fit delay {d} ms (fake: 150 ms camera + 20 ms tick), RMS {r['rms']:.2f}°")
    assert 140 <= d <= 200


def test_serial_rows_carry_the_displayed_bearing(tmp_path, monkeypatch):
    """Each serial row's bearing must equal the frame shown at its host time."""
    app, fake, out = run_app_with_fake(tmp_path, monkeypatch,
                                       ["--path", "random", "--amp", "20", "--seed", "7", "--duration", "3"])
    meta, rows = at.read_log(str(out))
    assert meta["path"]["seed"] == 7
    ft, fb, _ = at.frames_of(rows)
    ser = [r for r in rows if r["kind"] == "serial" and r["phase"] == "run"]
    t = np.array([float(r["host_t"]) for r in ser])
    b = np.array([float(r["bearing_deg"]) for r in ser])
    assert np.allclose(at.bearing_at(ft, fb, t), b, atol=1e-3)


# ================================================================= command line, as Chu would run it

def test_cli_dry_run_no_serial(tmp_path):
    out = tmp_path / "cli.csv"
    cmd = [sys.executable, os.path.join(HOST, "target_screen.py"), "--dry-run", "--no-serial",
           "--path", "sine", "--duration", "3", "--countdown", "0", "--hold", "0", "--out", str(out)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                         env=dict(os.environ, SDL_VIDEODRIVER="dummy"))
    assert res.returncode == 0, res.stderr
    fps = float(re.search(r"([\d.]+) fps", res.stdout).group(1))
    print("\n" + res.stdout.strip().splitlines()[-1])
    assert 57 <= fps <= 63
    meta, rows = at.read_log(str(out))
    assert meta["port"] is None and sum(r["kind"] == "frame" for r in rows) > 170


# ================================================================= binary telemetry (M7) through the logger

def test_telemetry_frames_pred_mode_and_obs_skipped(tmp_path):
    """SAMPLE frames (mode 2 = PRED) + OBS debug frames + a text line, split into odd chunks,
    go through load_parser('telemetry') → TrialLog → analysis. OBS rows must not count as data."""
    telemetry = pytest.importorskip("telemetry")      # host/telemetry.py exists from M7 on
    import analyze_trials as atr
    stream = telemetry.encode_text("boot ok")
    for k in range(100):                                # 2 s at 50 Hz, pan = 5° while bearing = 10°
        stream += telemetry.encode_sample(seq=k, t_us=3_000_000 + 20_000 * k, cx=80.0, pan=5.0, mode=2, flags=4)
        stream += telemetry.encode_obs(k, 3_000_000 + 20_000 * k, [0.1] * 11, 0.5)
    path = tmp_path / "tele.csv"
    log = sl.TrialLog(str(path), {"path": {"path": "still"}})
    parser = sl.load_parser("telemetry")
    for i in range(30):                                 # frames shown: 10° for the whole run
        log.row(100 + i * 0.1, "frame", (10.0, 0.0, i * 0.1, "run"))
    sent = 0                                            # bytes "arrive" in real time (25+61 bytes per 20 ms)
    for start in range(0, len(stream), 37):
        sent += 37
        host_t = 100.05 + 0.02 * sent / 86
        for item in parser.feed(stream[start:start + 37]):
            log.row(host_t, "serial", (10.0, 0.0, 0.0, "run"), sl.item_to_text(item))
    log.close()
    _, rows = at.read_log(str(path))
    assert sum('"kind": "obs"' in r["line"] for r in rows) == 100
    r = at.tracking_error(str(path), at.parse_args([str(path), "--time-col", "time_s"]))
    assert r["n"] == 100 and r["rms"] == pytest.approx(5.0) and r["valid_pct"] == 100.0
    assert atr.mode_check(str(path), "PRED") == 100.0
