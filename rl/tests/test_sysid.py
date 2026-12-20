"""analyze_sysid.py must find the flaw parameters that the simulator used to make the fake logs.

    cd rl && python3 -m pytest -q tests          (about 30 s)
"""
import json
import os
import sys

import numpy as np
import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
RL_CHU = os.path.dirname(TESTS)
sys.path[:0] = [TESTS, RL_CHU, os.path.join(RL_CHU, "..", "host")]
import synth_logs                                       # noqa: E402
import analyze_sysid as sysid                       # noqa: E402

# allowed error per parameter: (absolute, relative) - the larger one counts
TOL = {"hidden": (0.015, 0), "hidden_jitter": (0.025, 0), "period": (0.002, 0), "proc": (0.006, 0), "hfov": (0.7, 0), "boresight": (0.3, 0),
       "noise_e": (0.0005, 0.3), "drop": (0.02, 0), "gyro_bias": (0.01, 0), "tau": (0, 0.15), "vmax": (0, 0.15),
       "gain": (0.02, 0), "backlash": (0.3, 0), "deadband": (0.3, 0)}
DISPLAY_LAG = 0.008          # synth_logs default: flip -> glass. It is part of the hidden delay the analysis sees.

OTHER = {"tau": 0.045, "vmax": 450.0, "deadband": 0.6, "backlash": 1.2, "gain": 1.02, "period": 0.142,
         "proc": 0.050, "hidden": 0.11, "hidden_jitter": 0.0, "drop": 0.0, "noise_e": 0.001, "hfov": 28.0, "boresight": -0.8,
         "gyro_bias": -0.06}


def check(params, measured, skip=()):
    bad = []
    for name, (abs_tol, rel_tol) in TOL.items():
        if name in skip:
            continue
        truth = params[name] + (DISPLAY_LAG if name == "hidden" else 0.0)
        got = measured["params"][name]["value"]
        if abs(got - truth) > max(abs_tol, rel_tol * abs(truth)):
            bad.append(f"{name}: true {truth:.4f}, measured {got:.4f}")
    assert not bad, "; ".join(bad)


@pytest.mark.parametrize("params", [synth_logs.TRUE, OTHER], ids=["typical", "other"])
def test_recovers_parameters(tmp_path, params):
    files = synth_logs.make_m8_set(str(tmp_path), params)
    out = sysid.main([*files.values(), "--out", str(tmp_path / "measured.json"), "--fig-dir", str(tmp_path / "fig")])
    check(params, out)
    assert len(os.listdir(tmp_path / "fig")) == 6                    # one plot per test
    assert out["extra"]["vmax_is_lower_bound"] is False


def test_m7_json_frames(tmp_path):
    """The same analysis on decoded M7 telemetry frames (JSON rows) instead of LOG text rows."""
    files = synth_logs.make_m8_set(str(tmp_path), synth_logs.TRUE, fmt="json", seed=5)
    out = sysid.main([*files.values(), "--out", str(tmp_path / "m.json"), "--no-plot"])
    check(synth_logs.TRUE, out)


def test_detects_each_test(tmp_path):
    files = synth_logs.make_m8_set(str(tmp_path), synth_logs.TRUE)
    for kind, path in files.items():
        assert sysid.Log(path).kind() == kind


def test_backlash_split_assumed_without_wiggle(tmp_path):
    files = synth_logs.make_m8_set(str(tmp_path), synth_logs.TRUE)
    out = sysid.analyze({"rev": files["rev"]}, str(tmp_path / "m.json"), "", plot=False)
    p, total = out["params"], synth_logs.TRUE["deadband"] + synth_logs.TRUE["backlash"]
    assert abs(p["deadband"]["value"] + p["backlash"]["value"] - total) < 0.3
    assert "assumed" in p["backlash"]["how"]


def test_sim_uses_measured_json(tmp_path):
    files = synth_logs.make_m8_set(str(tmp_path), synth_logs.TRUE)
    sysid.main([*files.values(), "--out", str(tmp_path / "measured.json"), "--no-plot"])
    import sim
    ranges = sim.load_ranges(str(tmp_path / "measured.json"))
    measured = json.load(open(tmp_path / "measured.json"))["params"]
    for name, (low, high) in ranges.items():
        if name not in measured:                 # dead / imu_lag / disp are not identified from logs: they come from sim.DEFAULTS
            continue
        v = measured[name]["value"]
        assert low <= v <= high and np.isclose((low + high) / 2, v) or low == 0.0, name
    assert np.isclose(ranges["tau"][0], 0.7 * measured["tau"]["value"])


def test_sim_vs_real_replay(tmp_path):
    """A closed-loop run logged from the sim, replayed with the true parameters, must look the same."""
    import target_paths as tp
    from baselines import PI
    import sim_vs_real
    log = synth_logs.make_log(str(tmp_path / "sine-PID.csv"), synth_logs.TRUE, tp.SinePath(20, 0.25), 20,
                              controller=PI(), seed=3)
    r = sim_vs_real.replay(log, PI(), params=synth_logs.TRUE)
    assert abs(r["rms_sim"] - r["rms_real"]) < 0.15 * r["rms_real"]
    assert r["rms_diff"] < 2.0                   # sim vs sim with different noise seeds (log seed+1, replay seed 1): a noise floor of ~1.6 deg on a 20 deg sine
