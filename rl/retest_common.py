"""R10 shared harness: one episode of any arm on a fixed plant / path / seed, same rig construction for every arm (paired).
Scoring = audit_r1.ep convention: RMS of true |error| after the first 3 s of a 30 s episode (1500 ticks)."""
import os, sys, math, json
os.environ.setdefault("SIM_PRED_GATE", "fw")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import numpy as np
import sim
from sim import build_rig, limit, ResidualEnv, DT
from baselines import PI, PIPred, rms
import audit_r1 as r1
from target_paths import TrianglePath, HoldMovePath

PLANTS = {"P1_FIT": dict(deadband=0.46, backlash=0.92, gain=1.26, rig_noise=0.1),
          "P2_DB_HEAVY": dict(deadband=0.92, backlash=0.46, gain=1.26, rig_noise=0.1),
          "P3_BL_HEAVY": dict(deadband=0.23, backlash=1.38, gain=1.26, rig_noise=0.1),
          "P4_NOISE03": dict(deadband=0.46, backlash=0.92, gain=1.26, rig_noise=0.3),
          "P5_LAT60": dict(deadband=0.46, backlash=0.92, gain=1.26, rig_noise=0.1, _proc=0.06),
          "P6_LAT120": dict(deadband=0.46, backlash=0.92, gain=1.26, rig_noise=0.1, _proc=0.12)}
def _tri(): p = TrianglePath(15, 0.125); return lambda t: float(p.bearing(t))
def _hm(): p = HoldMovePath(15, 7); return lambda t: float(p.bearing(t))
PATHS_IF = ["rand1", "rand2", "sine12", "still6"]          # in-family rig paths
PATHS_OOF = {"tri15": _tri, "holdmove": _hm, "sine0.8": lambda: (lambda t: r1.ramp(t / 2.0) * 8 * math.sin(2 * math.pi * 0.8 * t))}
def path_of(name): return PATHS_OOF[name]() if name in PATHS_OOF else r1.path_of(name)
TICKS, SKIP = 1500, 150

def make_rig(plant, path, seed, ranges=None):
    rig = build_rig("random", seed, ranges)
    rig.p.update({k: v for k, v in PLANTS[plant].items() if not k.startswith("_")})
    if "_proc" in PLANTS[plant]: rig.p["proc"] += PLANTS[plant]["_proc"]
    rig.path = path_of(path); return rig

def metrics(er, ths, pans):
    e = np.array(er[SKIP:]); pn, tt = np.array(pans[SKIP:]), np.array(ths[SKIP:])
    return dict(rms=rms(np.abs(e)), nomean=rms(e - e.mean()), s3=float(np.sqrt(np.mean(np.diff(pn, 2) ** 2))), s1=float(np.mean(np.abs(np.diff(tt)))), travel=float(np.sum(np.abs(np.diff(tt)))))

def classic(cfg, cal, plant, path, seed, pi_only=False, ranges=None):
    rig = make_rig(plant, path, seed, ranges); c = PI(cfg.get("kp", 5), cfg.get("ki", 40)) if pi_only else PIPred(**cfg); c.reset()
    th, er, ths, pans = 0.0, [], [], []
    for _ in range(TICKS):
        th = limit(c.track(rig.read()), th); rig.step(th / cal); er.append(rig.err()); ths.append(th); pans.append(rig.pan)
    return metrics(er, ths, pans)

_pol = {}
def rl(run, plant, path, seed, ranges=None):
    from to_npz import NumpyPolicy
    cfg = json.load(open(os.path.join(run, "config.json"))); cfg.pop("wide", None)
    if run not in _pol: _pol[run] = NumpyPolicy(os.path.join(run, "policy.npz"))
    pol, env = _pol[run], ResidualEnv(**cfg)
    rig = make_rig(plant, path, seed, ranges); env.reset(options={"kind": "random", "seed": seed, "ranges": ranges})
    env.rig = rig; env.base.reset(); env.predictor.reset()
    env.theta, env.residual, env.k = 0.0, 0.0, 0
    env.e_prev, env.e_now, env.last_capture = 0.0, 0.0, -1.0; env.s_speed = env.s_pe = env.pe_f = 0.0
    obs = env.observe(rig.read()); er, ths, pans = [], [], []
    for _ in range(TICKS):
        obs, _, _, _, info = env.step([pol.residual(obs) / env.res_max]); er.append(info["err"]); ths.append(env.theta); pans.append(rig.pan)
    return metrics(er, ths, pans)
