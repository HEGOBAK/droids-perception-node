"""AUDIT R6 / gate 9: firmware learned predictor (pipred_mlp_*) equals rl/m15_pred.Learned on a random frame sequence incl. a gap; FILT 3/4 parameter table equals results/AUDIT/r4/params.json."""
import ctypes, json, os, re, subprocess, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.join(HERE, "..", "..", "firmware", "main", "exercises", "m9"); ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "rl"))

def _lib():
    out = os.path.join(tempfile.mkdtemp(), "pipred.so")
    subprocess.check_call(["cc", "-shared", "-fPIC", "-O1", "-I", SRC, os.path.join(SRC, "pipred.c"), "-o", out, "-lm"]); return ctypes.CDLL(out)

class P(ctypes.Structure):
    _fields_ = [("t", ctypes.c_int64 * 64), ("pan", ctypes.c_float * 64), ("first", ctypes.c_int), ("count", ctypes.c_int), ("have", ctypes.c_bool),
                ("W", ctypes.c_float), ("V", ctypes.c_float), ("A", ctypes.c_float), ("tw_us", ctypes.c_int64),
                ("bW", ctypes.c_float * 4), ("bV", ctypes.c_float * 4), ("bA", ctypes.c_float * 4), ("bEma", ctypes.c_float * 4), ("bN", ctypes.c_int),
                ("sT", ctypes.c_int64 * 8), ("sW", ctypes.c_float * 8), ("sN", ctypes.c_int)]

def test_mlp_matches_python():
    import m15_pred
    os.environ.setdefault("SIM_PRED_GATE", "fw")
    lib = _lib(); lib.pipred_mlp_predict.restype = ctypes.c_float; lib.pipred_mlp_predict.argtypes = [ctypes.POINTER(P), ctypes.c_int64, ctypes.c_float]; lib.pipred_mlp_update.argtypes = [ctypes.POINTER(P), ctypes.c_int64, ctypes.c_float]
    L = m15_pred.Learned(os.path.join(ROOT, "results", "AUDIT", "r4", "mlp.npz")); p = P(); rng = np.random.default_rng(5); t = 1.0; samples = []; worst = 0.0
    for i in range(120):
        t += rng.uniform(0.128, 0.145) + (0.8 if i in (40, 90) else 0.0); w = 14 * np.sin(0.7 * t) + rng.normal(0, 0.3)
        tc = int(round(t * 1e6)) / 1e6
        if samples and tc - samples[-1][0] > 0.5: samples = []                     # same rule as PredCtl.track
        samples.append((tc, w)); samples = samples[-16:]
        lib.pipred_mlp_update(ctypes.byref(p), int(round(t * 1e6)), w)
        now = t + rng.uniform(0.0, 0.15); lead = 0.1
        worst = max(worst, abs(lib.pipred_mlp_predict(ctypes.byref(p), int(round(now * 1e6)), lead) - L.predict_at(now, lead, samples)))
    assert worst < 1e-2, worst

def test_param_table_matches_json():
    P_ = json.load(open(os.path.join(ROOT, "results", "AUDIT", "r4", "params.json"))); h = open(os.path.join(SRC, "pipred_params.h")).read()
    rows = re.findall(r"\{ \.kp = ([\d.]+)f, \.ki = ([\d.]+)f, \.L0 = (-?[\d.]+)f, \.alpha = ([\d.]+)f, \.beta = ([\d.]+)f, \.gamma = ([\d.]+)f, \.lead = ([\d.]+)f, \.ff = ([\d.]+)f, \.bl = ([\d.]+)f \}", h.split("ARM_PARAMS")[1])
    assert len(rows) == 5
    for idx, key in ((3, "S"), (4, "L_mlp")):
        got = [float(x) for x in rows[idx]]; want = [P_[key][k] for k in ("kp", "ki", "L0", "alpha", "beta", "gamma", "lead", "ff", "bl")]
        assert np.allclose(got, want), (key, got, want)
    cal = re.search(r"ARM_CAL\[5\] = \{([^}]*)\}", h).group(1); assert [float(x.strip().rstrip("f")) for x in cal.split(",")] == [1, 1, 1, P_["S"]["cal"], P_["L_mlp"]["cal"]]
