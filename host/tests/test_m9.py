"""M9 pipred.c on the host: pan_at interpolation, world bearing sign, filter on a ramp. Two tests only."""
import ctypes, math, os, subprocess, tempfile
import pytest

SRC = os.path.join(os.path.dirname(__file__), "..", "..", "firmware", "main", "exercises", "m9")


class Params(ctypes.Structure):
    _fields_ = [(n, ctypes.c_float) for n in "kp ki L0 alpha beta gamma lead ff bl".split()]


class Pred(ctypes.Structure):
    _fields_ = [("t", ctypes.c_int64 * 64), ("pan", ctypes.c_float * 64), ("first", ctypes.c_int), ("count", ctypes.c_int),
                ("have", ctypes.c_bool), ("W", ctypes.c_float), ("V", ctypes.c_float), ("A", ctypes.c_float), ("tw_us", ctypes.c_int64)]


@pytest.fixture(scope="module")
def lib():
    out = os.path.join(tempfile.mkdtemp(), "pipred.so")
    subprocess.check_call(["cc", "-shared", "-fPIC", "-O1", "-I", SRC, os.path.join(SRC, "pipred.c"), "-o", out, "-lm"])
    L = ctypes.CDLL(out)
    L.pipred_pan_at.restype = ctypes.c_float; L.pipred_pan_at.argtypes = [ctypes.POINTER(Pred), ctypes.c_int64]
    L.pipred_world_bearing.restype = ctypes.c_float
    L.pipred_world_bearing.argtypes = [ctypes.POINTER(Pred), ctypes.c_int64] + [ctypes.c_float] * 3
    L.pipred_push_pan.argtypes = [ctypes.POINTER(Pred), ctypes.c_int64, ctypes.c_float]
    L.pipred_update.argtypes = [ctypes.POINTER(Pred), ctypes.POINTER(Params), ctypes.c_int64, ctypes.c_float]
    L.pipred_predict.restype = ctypes.c_float; L.pipred_predict.argtypes = [ctypes.POINTER(Pred), ctypes.c_int64, ctypes.c_float]
    return L


def test_pan_at_and_world_bearing_sign(lib):
    p = Pred()
    for k in range(100):                                   # 100 pushes into a 64 ring: the oldest are overwritten
        lib.pipred_push_pan(ctypes.byref(p), k * 20000, float(k))    # pan = 1 deg per tick
    assert p.count == 64
    assert lib.pipred_pan_at(ctypes.byref(p), 90 * 20000 + 10000) == pytest.approx(90.5)
    assert lib.pipred_pan_at(ctypes.byref(p), 0) == pytest.approx(36.0)        # clamps to the oldest kept
    # dot right of centre (e > 0) -> world bearing is to the RIGHT of pan (smaller); boresight adds directly
    w = lib.pipred_world_bearing(ctypes.byref(p), 90 * 20000, 0.5, 22.28, -1.39)
    assert w == pytest.approx(90 - math.degrees(math.atan(0.5 * math.tan(math.radians(22.28)))) - 1.39, abs=1e-3)
    assert w < 90 - 1.39


def test_filter_follows_ramp(lib):
    p = Pred(); k = Params(40, 20, 0.065, 0.5, 0.9, 0.02, 0.025, 0.5, 2)
    t = 0
    for i in range(60):                                    # frames every 135 ms, target at 20 deg/s
        t += 135000
        lib.pipred_update(ctypes.byref(p), ctypes.byref(k), t, 20.0 * t * 1e-6)
    assert p.V == pytest.approx(20.0, abs=1.0)
    assert lib.pipred_predict(ctypes.byref(p), t + 50000, 0.0) == pytest.approx(20.0 * (t + 50000) * 1e-6, abs=0.5)
