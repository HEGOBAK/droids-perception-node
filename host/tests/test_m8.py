"""pytest for M8: firmware sequence/parser (compiled with cc), clock sync, and every analysis on planted parameters.

Run:  .venv/bin/python -m pytest -q host/tests/test_m8.py
"""
import math
import os
import shutil
import subprocess

import numpy as np
import pytest

import analyze_m8 as am
import m8_sync
import m8_synth as syn

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
M8 = os.path.join(ROOT, "firmware", "main", "exercises", "m8")
STUBS = os.path.join(ROOT, "host", "tests", "stubs")
HERE = os.path.dirname(os.path.abspath(__file__))
needs_cc = pytest.mark.skipif(shutil.which("cc") is None, reason="no C compiler")


def build(tmp_path, harness, sources, extra_inc=()):
    exe = str(tmp_path / os.path.basename(harness).replace(".c", ""))
    inc = [f"-I{STUBS}", f"-I{M8}"] + [f"-I{p}" for p in extra_inc]
    subprocess.run(["cc", "-O1", "-Wall", *inc, "-o", exe, os.path.join(HERE, harness), *sources, "-lm"], check=True)
    return exe


# ================================================================= firmware: parser + sequences

@needs_cc
def test_command_parser(tmp_path):
    exe = build(tmp_path, "m8_commands_harness.c", [os.path.join(M8, "commands.c")],
                [os.path.join(ROOT, "firmware", "main", "exercises", "m7")])
    cases = {"TEST STEP": "arg=30.000", "TEST STEP 5": "arg=5.000", "TEST STEP 99": "NAK", "TEST STEP 0": "NAK",
             "TEST REV": "dwell=800 cycles=5", "TEST REV 500 3": "dwell=500 cycles=3", "TEST REV 100": "NAK",
             "TEST REV 800 5 9": "NAK", "TEST HOLD -12.5": "arg=-12.500", "TEST HOLD 50": "NAK", "TEST HOLD x": "NAK",
             "TEST OFF": "type=4", "PING 17": "PING 17", "PING -1": "NAK", "PING": "NAK", "MODE PRED": "value=2",
             "TRIM -5": "value=-5", "TEST STEPX": "NAK", "TEST": "NAK"}
    out = subprocess.run([exe, *cases], capture_output=True, text=True, check=True).stdout.splitlines()
    for (line, want), got in zip(cases.items(), out):
        assert want in got, (line, got)


def run_seq(tmp_path, *args):
    exe = build(tmp_path, "m8_seq_harness.c", [os.path.join(M8, "test_seq.c")])
    lines = subprocess.run([exe, *map(str, args)], capture_output=True, text=True, check=True).stdout.splitlines()
    dones = [int(l.split()[1]) for l in lines if l.startswith("DONE ") and not l.startswith("DONES")]
    rows = np.array([[float(x) for x in l.split()] for l in lines if not l.startswith("DONE")])
    return rows, dones           # columns: tick, theta, slew


@needs_cc
def test_step_sequence(tmp_path):
    rows, dones = run_seq(tmp_path, "STEP", 5)
    theta, slew = rows[:, 1], rows[:, 2]
    free = np.flatnonzero(slew == 0)
    assert len(dones) == 1
    # 20 dwell levels of 1.0 s, strictly alternating +5, -5, no slew limit
    t = free[0]
    levels = [theta[t + 50 + 100 * k] for k in range(20)]
    assert levels == [5, -5] * 10
    assert 1999 <= free[-1] - free[0] + 1 <= 2000
    assert abs(theta[free[0] - 1] - (-5)) < 0.31                    # started from -amp (pre-position)
    assert dones[0] == free[-1] + 1 and theta[-1] == 0              # DONE once, then back to 0


@needs_cc
def test_rev_sequence(tmp_path):
    rows, dones = run_seq(tmp_path, "REV", 0, 400, 2)               # 400 ms stairs, 2 cycles
    theta, slew = rows[:, 1], rows[:, 2]
    free = np.flatnonzero(slew == 0)
    levels = [theta[free[0] + 20 + 40 * k] for k in range(2 * 64)]
    one = list(-4 + 0.25 * np.arange(1, 33)) + list(4 - 0.25 * np.arange(1, 33))
    assert np.allclose(levels, one * 2)
    assert levels[0] == -3.75 and levels[31] == 4.0 and levels[63] == -4.0
    assert len(dones) == 1 and theta[-1] == 0
    # settled at -4 for >= 2 s before the first stair
    assert np.all(np.abs(theta[free[0] - 200:free[0]] + 4) < 0.31)


@needs_cc
def test_hold_never_done(tmp_path):
    rows, dones = run_seq(tmp_path, "HOLD", 7.5)
    assert dones == [] and abs(rows[-1, 1] - 7.5) < 1e-6 and np.all(rows[:, 2] == 1)


# ================================================================= host: clock sync

def test_clock_offset_and_drift(tmp_path):
    p = str(tmp_path / "sync.csv")
    rows = syn.ping_rows(1.0, 0, 40, seed=1) + syn.ping_rows(70.0, 1000, 40, seed=2)
    syn.write_log(p, {"label": "x"}, rows)
    run = m8_sync.Run(p)
    clock = m8_sync.fit_clock(run)
    for h in (1.5, 35.0, 70.5):
        err = float(clock.esp_to_host(syn.esp_of_host(h)) - h)
        assert abs(err) < 0.0015, (h, err)                        # +-1.5 ms
    assert abs(clock.drift_ppm - 20) < 40                         # two groups 70 s apart: drift is only roughly visible


def test_serialisation_skew_is_removed(tmp_path):
    """Symmetric USB delay but a 6x longer reply at 115200 baud: uncorrected the offset is ~0.9 ms off."""
    p = str(tmp_path / "sync2.csv")
    rows = syn.ping_rows(1.0, 0, 40, fwd_extra=(0.001, 0.001), back_extra=(0.001, 0.001), seed=4)
    syn.write_log(p, {}, rows)
    clock = m8_sync.fit_clock(m8_sync.Run(p))
    assert abs(float(clock.esp_to_host(syn.esp_of_host(1.5)) - 1.5)) < 0.0003


# ================================================================= host: the analyses

def test_latency_recovers_L0(tmp_path):
    p = str(tmp_path / "latency.csv")
    syn.camera_log(p, "latency", L0=0.040, L_disp=0.020, seed=2)
    res, errors = am.analyze([p], l_disp_ms=20.0)
    assert not errors, errors
    r = res["latency"]
    assert r["n_used"] >= 30
    assert abs(r["T_frame_ms"] - 135) < 2
    assert abs(r["L0_ms"] - 40) < 12 and abs(r["L0_median_ms"] - 40) < 15, r     # ~39 jumps: +-8 ms is the method, not a bug
    lo, hi = r["L0_ci90_ms"]
    assert lo < r["L0_ms"] < hi and hi - lo < 40
    assert abs(r["D_mean_ms"] - (r["D_p5_ms"] + r["T_frame_ms"] / 2)) < 25


def test_latency_negative_L0(tmp_path):
    """Rolling shutter: the stamp can be earlier than the photons."""
    p = str(tmp_path / "latency.csv")
    syn.camera_log(p, "latency", L0=-0.050, L_disp=0.020, seed=2)
    res, errors = am.analyze([p], l_disp_ms=20.0)
    assert not errors, errors
    assert abs(res["latency"]["L0_ms"] - (-50)) < 14


@pytest.mark.parametrize("sign", [1, -1])
def test_scale_fit(tmp_path, sign):
    p = str(tmp_path / "scale.csv")
    syn.camera_log(p, "scale", L0=0.040, L_disp=0.020, theta_h=28.0, beta=1.2, sign=sign)
    res, errors = am.analyze([p])
    assert not errors, errors
    r = res["scale"]
    assert r["e_sign"] == sign
    assert abs(r["theta_h_deg"] - 28.0) < 0.8 and abs(r["boresight_deg"] - 1.2) < 0.3
    assert abs(r["L_fit_ms"] - 60) < 5                             # L0 + L_disp


def test_step_tau_and_vmax(tmp_path):
    for amp in (5, 30):
        cmds = [-amp] * 150 + sum(([amp] * 100 + [-amp] * 100 for _ in range(10)), []) + [0] * 100
        sv = syn.Servo(W=0.0, td=0.020, tau=0.060, vmax=300.0, gain=0.95)
        syn.open_loop_log(str(tmp_path / f"step{amp}.csv"), "step", cmds, sv, f"step{amp}", f"TEST STEP {amp}")
    res, errors = am.analyze([str(tmp_path / "step5.csv"), str(tmp_path / "step30.csv")])
    assert not errors, errors
    small = min(res["step"], key=lambda r: r["amp_deg"])
    big = max(res["step"], key=lambda r: r["amp_deg"])
    assert small["n_steps"] >= 15
    assert abs(small["tau_ms"] - 60) < 15 and abs(small["t_dead_ms"] - 20) < 15, small
    assert abs(small["servo_gain"] - 0.95) < 0.03
    assert 200 < big["v_max_dps"] < 330, big                        # speed-limited at 300 deg/s
    assert am.flatten(res)["v_max_dps"] == big["v_max_dps"]


def rev_cmds(dwell_ticks=40, cycles=3):
    seq = [-4.0] * 250
    one = list(-4 + 0.25 * np.arange(1, 33)) + list(4 - 0.25 * np.arange(1, 33))
    for _ in range(cycles):
        for lvl in one:
            seq += [lvl] * dwell_ticks
    return seq + [0.0] * 50


def test_rev_dead_zone_one_number(tmp_path):
    p = str(tmp_path / "rev.csv")
    sv = syn.Servo(W=1.0, td=0.020, tau=0.060, vmax=300.0, gain=0.95, drift=0.004)   # 0.24 deg/min gyro drift
    syn.open_loop_log(p, "rev", rev_cmds(), sv, "rev", "TEST REV 400 3")
    res, errors = am.analyze([p])
    assert not errors, errors
    r = res["rev"]
    assert abs(r["W_rev_deg"] - 1.0) < 0.12, r                       # planted play 1.0 deg
    assert r["n_cycles"] == 3 and abs(r["servo_gain"] - 0.95) < 0.04
    assert abs(r["drift_dps"] - 0.004) < 0.002


def test_rev_no_play_gives_zero(tmp_path):
    p = str(tmp_path / "rev0.csv")
    sv = syn.Servo(W=0.0)
    syn.open_loop_log(p, "rev", rev_cmds(cycles=2), sv, "rev", "TEST REV 400 2")
    res, errors = am.analyze([p])
    assert not errors and abs(res["rev"]["W_rev_deg"]) < 0.1


def test_poke_rest_positions(tmp_path):
    """Hand pushes: the servo stops at one edge of its dead zone after a left push, the other after a right push."""
    p = str(tmp_path / "poke.csv")
    W = 0.8
    cmds, pan = [], []
    for k in range(14):
        edge = W / 2 if k % 2 == 0 else -W / 2
        pan += [edge * 3] * 15 + list(np.linspace(edge * 3, edge, 15)) + [edge] * 130      # push, release, rest 1.3 s
    pan = np.array(pan) + np.random.default_rng(1).normal(0, 0.03, len(pan))
    from m8_synth import sample_line, write_log
    rows = [(1.0 + i * 0.01, "run", "serial", math.nan, sample_line(i, 10 + i * 0.01, None, None, 0, 0.0, float(x), "TEST", False))
            for i, x in enumerate(pan)]
    rows.append((0.5, "countdown", "sent", math.nan, "TEST HOLD 0"))
    write_log(p, {"path": {"path": "still"}, "label": "poke"}, rows)
    res, errors = am.analyze([p])
    assert not errors, errors
    assert abs(res["poke"]["W_poke_deg"] - W) < 0.15


def test_still_numbers(tmp_path):
    p = str(tmp_path / "still.csv")
    syn.camera_log(p, "scale", L0=0.04)                              # reuse the camera model, then relabel
    text = open(p).read().replace('"label": "scale"', '"label": "still"').replace("TEST HOLD 0", "TEST HOLD 0")
    open(p, "w").write(text)
    res, errors = am.analyze([p], theta_h=28.0)
    assert not errors, errors
    r = res["still"]
    assert r["sigma_c_px"] > 0 and r["drop_rate"] == 0 and "sigma_w_deg" in r


def test_reset_in_log_is_flagged(tmp_path):
    p = str(tmp_path / "step5.csv")
    cmds = [-5] * 150 + [5] * 100
    syn.open_loop_log(p, "step", cmds, syn.Servo(), "step5", "TEST STEP 5")
    with open(p, "a") as f:
        f.write('9.0,0,run,serial,0.0,0,"RESET_REASON,15"\n')
    res, errors = am.analyze([p])
    assert errors and "reset" in errors[0] and res["reset_count"] == 1


def test_missing_pings_refuse(tmp_path):
    p = str(tmp_path / "latency.csv")
    syn.camera_log(p, "latency")
    lines = [l for l in open(p) if "PING" not in l and "PONG" not in l]
    open(p, "w").writelines(lines)
    res, errors = am.analyze([p])
    assert errors and "PING" in errors[0] and "latency" not in res


def test_real_telemetry_frames_load(tmp_path):
    """Frames encoded by telemetry.py and decoded by its Parser go through Run/frames() unchanged."""
    import json
    import telemetry
    par = telemetry.Parser()
    rows = []
    for i in range(30):
        buf = telemetry.encode_sample(seq=i, t_us=5_000_000 + 10_000 * i, cx=90.5, frame_age_ms=40 + i % 10,
                                      e=0.13, theta_cmd=-3.25, pan=-2.9, mode=3, flags=0b101)
        for it in par.feed(buf):
            d = dict(it)
            rows.append((1.0 + 0.01 * i, "run", "serial", math.nan, json.dumps(d)))
    rows.append((1.0, "run", "serial", math.nan, "RESET_REASON,1"))
    rows += [(0.5, "run", "frame", 0.0, "")] * 2
    p = str(tmp_path / "t.csv")
    syn.write_log(p, {"path": {"path": "still"}, "label": "still"}, rows)
    run = m8_sync.Run(p)
    S, e, cx, ok = am.frames(run)
    assert run.n == 30 and ok.all() and abs(cx[0] - 90.5) < 0.05 and abs(e[0] - 0.13) < 1e-4
    assert run.samples[0]["mode"] == "TEST" and run.resets == [1] and run.kind() == "still"
