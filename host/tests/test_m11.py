"""M11 policy.c on the host vs the numpy forward pass (host/export_policy.py): self-test, 2000 random inputs, NaN rejection."""
import ctypes, os, subprocess, sys, tempfile
import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SRC = os.path.join(ROOT, "firmware", "main", "exercises", "m11")
sys.path.insert(0, os.path.join(ROOT, "host"))
import export_policy as ep  # noqa: E402

RUN = os.path.join(ROOT, "rl", "runs", os.environ.get("M11_RUN", "l4q"))
NPZ = os.path.join(RUN, "policy.npz")


@pytest.fixture(scope="module")
def lib():
    out = os.path.join(tempfile.mkdtemp(), "policy.so")
    subprocess.check_call(["cc", "-shared", "-fPIC", "-O1", "-I", SRC, os.path.join(SRC, "policy.c"), "-o", out, "-lm"])
    L = ctypes.CDLL(out)
    L.policy_forward.restype = ctypes.c_bool
    L.policy_forward.argtypes = [ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float)]
    L.policy_self_test.restype = ctypes.c_float
    return L


def run(lib, obs):
    a = (ctypes.c_float * len(obs))(*obs)
    r = ctypes.c_float()
    ok = lib.policy_forward(a, ctypes.byref(r))
    return ok, r.value


def test_selftest_and_random_inputs_match_numpy(lib):
    assert 0 <= lib.policy_self_test() < 1e-3
    p = ep.load(NPZ, config=os.path.join(RUN, "config.json"), require_pred=False)
    rng = np.random.default_rng(0)
    n = p["W1"].shape[1]
    lo = np.array([-1, -1, 0, -25, -25, -0.5, -150, 0, -30, -80, 0] + [-25, -25, -1.5, -10] * ((n - 11) // 4))
    hi = np.array([1, 1, 0.5, 25, 25, 0.5, 150, 1, 30, 80, 0.5] + [25, 25, 1.5, 10] * ((n - 11) // 4))
    worst, clipped = 0.0, 0
    for _ in range(2000):
        obs = (lo + rng.random(n) * (hi - lo)).astype(np.float32)
        ok, r = run(lib, obs)
        want = ep.forward(p, obs.astype(np.float64))
        assert ok
        worst = max(worst, abs(r - want))
        clipped += abs(want) >= p["res_max"] - 1e-6
    print(f"max |C - numpy| = {worst:.2e} deg, at the clip {clipped}/2000")
    assert worst < 1e-3


def test_nan_rejected(lib):
    obs = [0.0] * 27
    obs[3] = float("nan")
    ok, r = run(lib, obs)
    assert not ok and r == 0.0
