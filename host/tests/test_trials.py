"""pytest tests for run_trials.py + analyze_trials.py (headless, fake ESP32 that honours MODE).

Run:  cd host && python3 -m pytest -q -s tests/test_trials.py      (~3 minutes: real-time trials)
"""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import analyze_trials as atr
import run_trials as rt
from fake_esp32 import FakeEsp32

HOST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# fake controllers: (camera/effective delay s, servo time constant s)
PLANTED = {"PID": (0.25, 0.15), "PRED": (0.09, 0.06), "RL": (0.04, 0.03)}
NULL = {m: (0.12, 0.08) for m in PLANTED}


def small_protocol(blocks=3, pilot=1, paths=None, duration=2.0):
    return {"name": "test", "master_seed": 123, "controllers": ["PID", "PRED", "RL"],
            "hypotheses": [{"name": "H1", "better": "RL", "than": "PRED"},
                           {"name": "H2", "better": "PRED", "than": "PID"}],
            "metric": "rms", "alpha": 0.05, "duration_s": duration, "discard_s": 0.5,
            "rehome_s": 0.4, "countdown_s": 0.1, "pilot_blocks": pilot, "blocks": blocks,
            "paths": paths or [{"name": "sine", "path": "sine", "amp": 20, "freq": 0.4},
                               {"name": "rand", "path": "random", "amp": 20, "max_rate": 50, "seed": 5}]}


def run_session(tmp_path, protocol, mode_params, stop_after=None, out=None, drift_deg_s=0.0):
    """Write the protocol, start a fake ESP32, run the session in-process (dummy video)."""
    pfile = tmp_path / "protocol.json"
    pfile.write_text(json.dumps(protocol))
    holder = {}
    fake = FakeEsp32(lambda: holder["s"].reader.display.get()[0] if "s" in holder else float("nan"),
                     mode_params=mode_params, noise_deg=0.2, drift_deg_s=drift_deg_s)
    fake.start()
    out = str(out or tmp_path / "M11")
    args = rt.parse_args([str(pfile), "--dry-run", "-D", "220", "--px-per-mm", "5",
                          "--port", fake.port, "--out", out])
    session = rt.Session(rt.load_protocol(str(pfile)), str(pfile), args)
    session.open()
    holder["s"] = session
    try:
        left = session.run(stop_after)
    finally:
        session.close()
        fake.stop()
    return out, left, fake, session


def analyse(out, tmp_path, extra=()):
    return atr.main([out, "--fig-dir", str(tmp_path / "fig"), "--boot", "2000"] + list(extra))


# ================================================================= order

def test_order_is_reproducible_and_balanced():
    p = small_protocol(blocks=4, pilot=1)
    a, b = rt.plan_trials(p), rt.plan_trials(json.loads(json.dumps(p)))
    assert a == b                                        # same protocol → same order
    assert rt.plan_trials(dict(p, master_seed=124)) != a
    cells = {(q["name"], c) for q in p["paths"] for c in p["controllers"]}
    for block in {t["block"] for t in a}:
        got = [(t["path"], t["mode"]) for t in a if t["block"] == block]
        assert sorted(got) == sorted(cells)              # each cell once per block
    orders = {tuple((t["path"], t["mode"]) for t in a if t["block"] == blk) for blk in {t["block"] for t in a}}
    assert len(orders) > 1                               # blocks are shuffled differently
    assert [t["block"] for t in a][:6] == ["P1"] * 6 and a[6]["block"] == "B01"
    shuffled_keys = dict(reversed(list(p.items())))
    assert rt.protocol_hash(shuffled_keys) == rt.protocol_hash(p)


def test_plan_cli_prints_order(tmp_path):
    pfile = tmp_path / "p.json"
    pfile.write_text(json.dumps(small_protocol()))
    res = subprocess.run([sys.executable, os.path.join(HOST, "run_trials.py"), str(pfile), "--plan"],
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 0 and "protocol hash" in res.stdout
    assert len([ln for ln in res.stdout.splitlines() if ln.strip()[:1].isdigit()]) == 24


# ================================================================= statistics

def test_wilcoxon_own_matches_scipy_and_known_values(monkeypatch):
    assert atr.wilcoxon_less_exact([-1, -2, -3, -4, -5, -6])[1] == pytest.approx(1 / 64)
    assert atr.wilcoxon_less_exact([1, 2, 3, 4, 5, 6])[1] == pytest.approx(1.0)
    scipy_stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(0)
    for n in [5, 8, 13, 24, 40]:
        d = rng.normal(-0.3, 1, n)                       # continuous → no ties
        ours = atr.wilcoxon_less_exact(d)[1]
        theirs = scipy_stats.wilcoxon(d, alternative="less", method="exact").pvalue
        assert ours == pytest.approx(theirs, rel=1e-9)
    d = np.round(rng.normal(-0.3, 1, 80), 1)            # ties, large n → normal approximation
    ours = atr.wilcoxon_less_exact(d)[1]
    theirs = scipy_stats.wilcoxon(d, alternative="less", method="approx", correction=True).pvalue
    assert ours == pytest.approx(theirs, rel=1e-6)
    monkeypatch.setitem(sys.modules, "scipy.stats", None)   # pretend scipy is not installed
    assert atr.wilcoxon_less(d)[2] == "normal approx"


def test_holm_and_bootstrap():
    assert atr.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    d = np.random.default_rng(1).normal(-1, 0.5, 30)
    lo, hi = atr.bootstrap_median_ci(d, 4000, 0)
    assert lo < np.median(d) < hi < 0


def test_false_positive_rate_and_power_on_synthetic_pairs():
    """Null: differences symmetric around 0 → H rejected in ≤ ~5 % of 1000 sessions.
    Planted effect of 0.5 SD with 24 pairs → rejected most of the time."""
    rng = np.random.default_rng(2)
    null = [atr.wilcoxon_less_exact(rng.normal(0, 1, 24))[1] <= 0.05 for _ in range(1000)]
    power = [atr.wilcoxon_less_exact(rng.normal(-0.5, 1, 24))[1] <= 0.05 for _ in range(300)]
    print(f"\nsynthetic: false-positive rate {np.mean(null):.3f}, power (0.5 SD, n=24) {np.mean(power):.2f}")
    assert np.mean(null) <= 0.065
    assert np.mean(power) >= 0.6


# ================================================================= end-to-end sessions

def test_session_planted_effect_is_detected(tmp_path):
    out, left, fake, _ = run_session(tmp_path, small_protocol(), PLANTED)
    assert left == 0
    plan = rt.plan_trials(small_protocol())
    assert fake.modes_seen == [t["mode"] for t in plan]  # MODE sent before every trial, in plan order
    files = sorted(f for f in os.listdir(out) if f.endswith(".csv"))
    assert len(files) == 24 and "manifest.json" in os.listdir(out)
    meta = json.loads(open(os.path.join(out, files[0])).readlines()[1][len("# meta="):])
    assert meta["trial"]["file"] == files[0] and meta["rehome"] == 0.4 and meta["home_after"]
    res = analyse(out, tmp_path)
    t1, t2 = res["tests"]
    print(f"\nplanted: H1 median {t1['median']:+.2f}° p {t1['p']:.4f} Holm {t1['p_holm']:.4f}; "
          f"H2 median {t2['median']:+.2f}° p {t2['p']:.4f} Holm {t2['p_holm']:.4f}")
    assert len(res["results"]) == 18                     # pilot block excluded
    assert t1["n"] == t2["n"] == 6
    assert t1["reject"] and t2["reject"]
    assert t2["median"] < t1["median"] < 0 and t1["ci"][1] < 0
    assert os.path.exists(tmp_path / "fig" / "rms_by_controller.png")


def test_drift_correction_removes_gyro_drift(tmp_path):
    """Fake IMU drifts 0.5 °/s (a big drift). Without correction the error grows with time;
    with --drift-correct (still windows at 0° before/after each trial) it is back near the no-drift RMS."""
    protocol = small_protocol(blocks=1, pilot=0, paths=[{"name": "still", "path": "still", "bearing": 8}])
    protocol["rehome_s"] = 1.6
    out, _, _, _ = run_session(tmp_path, protocol, PLANTED, drift_deg_s=0.5)
    raw = analyse(out, tmp_path)["results"]
    fixed = analyse(out, tmp_path, ["--drift-correct"])["results"]
    for r, f in zip(raw, fixed):
        print(f"\ndrift {r['file']}: RMS raw {r['rms']:.2f}° → corrected {f['rms']:.2f}°")
        assert f["rms"] < 0.5 and f["rms"] < r["rms"] / 3     # true still-tracking error ≈ 0.2° (noise)


def test_session_null_fake_shows_no_effect(tmp_path):
    out, _, _, _ = run_session(tmp_path, small_protocol(), NULL)
    res = analyse(out, tmp_path)
    rms = np.median([r["rms"] for r in res["results"]])
    for t in res["tests"]:
        print(f"\nnull: {t['name']} median {t['median']:+.3f}° (RMS ~{rms:.1f}°) "
              f"CI [{t['ci'][0]:+.3f}, {t['ci'][1]:+.3f}] p {t['p']:.3f} Holm {t['p_holm']:.3f}")
        assert abs(t["median"]) < 0.05 * rms             # planted effects are 30-60 % of RMS
    # Under the null, p is uniform: with 6 pairs the smallest possible p is 1/64, so Holm can
    # only reject if all 6 differences point the same way (1.6 % per hypothesis).
    assert not any(t["reject"] for t in res["tests"])


def test_resume_after_crash_and_pause_key(tmp_path, monkeypatch):
    protocol = small_protocol(blocks=2, pilot=0, paths=[{"name": "sine", "path": "sine", "amp": 15, "freq": 0.3}],
                              duration=1.0)
    plan = rt.plan_trials(protocol)
    out, left, _, _ = run_session(tmp_path, protocol, PLANTED, stop_after=2)
    assert left == 4
    first = {t["file"]: os.path.getmtime(os.path.join(out, t["file"])) for t in plan[:2]}
    crashed = os.path.join(out, plan[2]["file"] + ".partial")
    open(crashed, "w").write("half a trial")             # as if the Mac died during trial 3

    import pygame
    pauses = []
    original = rt.Session.pause_screen

    def pause_and_continue(self, todo):                  # press SPACE on the pause screen
        pauses.append(todo[0]["file"])
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "))
        return original(self, todo)
    monkeypatch.setattr(rt.Session, "pause_screen", pause_and_continue)
    real_open = rt.Session.open

    def open_and_press_p(self):                          # P pressed during the first resumed trial
        real_open(self)
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, mod=0, unicode="p"))
    monkeypatch.setattr(rt.Session, "open", open_and_press_p)

    out, left, fake, session = run_session(tmp_path, protocol, PLANTED, out=out)
    assert left == 0
    assert fake.modes_seen == [t["mode"] for t in plan[2:]]          # only the missing trials, in order
    assert {f: os.path.getmtime(os.path.join(out, f)) for f in first} == first   # untouched
    assert any(".crashed-" in f for f in os.listdir(out)) and not os.path.exists(crashed)
    assert pauses == [plan[3]["file"]]                   # paused after trial 3, before trial 4
    m = json.load(open(os.path.join(out, "manifest.json")))
    assert all(m["trials"][t["file"]]["status"] == "done" for t in plan)
