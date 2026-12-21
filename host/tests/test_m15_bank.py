"""M15: firmware filter bank (pipred.c) equals rl/m15_pred.Bank on a random frame sequence (incl. a gap)."""
import ctypes, os, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "..", "firmware", "main", "exercises", "m9")
sys.path.insert(0, os.path.join(HERE, "..", "..", "rl"))

def test_bank_matches_python():
    from m15_pred import Bank
    out = os.path.join(tempfile.mkdtemp(), "pipred.so")
    subprocess.check_call(["cc", "-shared", "-fPIC", "-O1", "-I", SRC, os.path.join(SRC, "pipred.c"), "-o", out, "-lm"])
    lib = ctypes.CDLL(out)
    class P(ctypes.Structure):
        _fields_ = [("t", ctypes.c_int64 * 64), ("pan", ctypes.c_float * 64), ("first", ctypes.c_int), ("count", ctypes.c_int), ("have", ctypes.c_bool),
                    ("W", ctypes.c_float), ("V", ctypes.c_float), ("A", ctypes.c_float), ("tw_us", ctypes.c_int64),
                    ("bW", ctypes.c_float * 4), ("bV", ctypes.c_float * 4), ("bA", ctypes.c_float * 4), ("bEma", ctypes.c_float * 4), ("bN", ctypes.c_int)]
    class K(ctypes.Structure): _fields_ = [(n, ctypes.c_float) for n in "kp ki L0 alpha beta gamma lead ff bl".split()]
    lib.pipred_bank_predict.restype = ctypes.c_float; lib.pipred_bank_predict.argtypes = [ctypes.POINTER(P), ctypes.c_int64, ctypes.c_float]
    lib.pipred_bank_update.argtypes = [ctypes.POINTER(P), ctypes.c_int64, ctypes.c_float]
    lib.pipred_update.argtypes = [ctypes.POINTER(P), ctypes.POINTER(K), ctypes.c_int64, ctypes.c_float]
    p = P(); k = K(0, 0, 0, 0.7, 0.7, 0.1, 0.025, 0.75, 2); b = Bank(lam=4.0, r=0.1); rng = np.random.default_rng(3); t = 1.0; worst = 0.0
    for i in range(80):
        t += rng.uniform(0.128, 0.145) + (0.8 if i == 40 else 0.0); w = 10 * np.sin(0.9 * t) + rng.normal(0, 0.4)
        lib.pipred_bank_update(ctypes.byref(p), int(t * 1e6), w); lib.pipred_update(ctypes.byref(p), ctypes.byref(k), int(t * 1e6), w); b.update(t, w, None)
        now = t + rng.uniform(0, 0.15)
        worst = max(worst, abs(lib.pipred_bank_predict(ctypes.byref(p), int(now * 1e6), 0.025) - b.predict(now + 0.025, None)))
    assert worst < 1e-2, worst
