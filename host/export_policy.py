#!/usr/bin/env python3
"""Turn a trained residual policy (.npz written by rl/to_npz.py) into
firmware/main/exercises/m11/policy_weights.h.

The .npz (PyTorch nn.Linear order, weight = [out, in]):
    W1 (H1, N)  b1 (H1,)   tanh
    W2 (H2, H1) b2 (H2,)   tanh
    W3 (1, H2)  b3 (1,)    linear, then clipped to [-1, 1]  (SB3 PPO deterministic action)
    obs_mean (N,) obs_std (N,)   x = clip((obs - mean) / std, -10, 10)   (VecNormalize)
    res_max / RES_MAX     residual (deg) = action * res_max
    base  'pi' | 'pipred' the controller the residual was trained on top of
    extra bool            N = 11: the 8 standard inputs + 3 predictor features
    pred     JSON text: the predictor parameters the policy was trained with (rl/to_npz.py writes it)
N = 8 or 11 is read from W1. Inputs 9-11 and a 'pipred' base need the predictor parameters the
policy was TRAINED with. Taken, in this order, from: --pred <pred_params.json> / --config
<run>/config.json (must agree with the npz's 'pred' if it has one), the npz key 'pred', or a
config.json next to the .npz.

POLICY_PRED_PARAMS is emitted in pipred_params_t field order (kp, ki, L0, alpha, beta, gamma, lead,
ff, bl). POLICY_ID hashes them in the older PRED_ID_KEYS order so existing ids do not change.

From the repo root:
    python3 host/export_policy.py rl/runs/example/policy.npz -o firmware/main/exercises/m11/policy_weights.h
    python3 host/export_policy.py rl/runs/example/policy.npz --print-test     # self-test vectors only
    python3 host/export_policy.py --zeros -o firmware/main/exercises/m11/policy_weights.h  # residual always 0, base PI
"""
import argparse
import json
import os
import sys
import zlib

import numpy as np

OBS_CLIP = 10.0
STD_FLOOR = 1e-6
PRED_KEYS = ["kp", "ki", "L0", "alpha", "beta", "gamma", "lead", "ff", "bl"]      # pipred_params_t order
PRED_ID_KEYS = ["kp", "ki", "L0", "alpha", "beta", "lead", "ff", "bl", "gamma"]   # POLICY_ID hash order (keep: ids stay stable)
OBS_NAMES = ["e", "e_prev", "frame_age_s", "pan_deg", "theta_prev_deg", "I", "pan_rate_dps", "target_valid",
             "pred_err_deg", "target_speed_dps", "est_age_s"] + [f"h{k}_{nm}" for k in range(1, 9) for nm in ("pan", "theta_prev", "residual_prev", "pred_err")]   # M11b: oldest history tick first


def _scalar(data, key, default=None):
    if key not in data:
        return default
    v = data[key]
    return v.item() if hasattr(v, "item") else v


# Self-test inputs: fixed, realistic (units as in the input table), one per situation.
TEST_INPUTS = [
    # e,    e_prev, age,  pan,   theta_prev, I,     rate,  valid, pred_err, v,     est_age
    [0.02,  0.01,   0.08, 3.0,   3.2,        0.01,  0.5,   1.0,   0.4,      0.0,   0.15],   # target centred, still
    [-0.25, -0.20,  0.12, -10.0, -12.0,      -0.05, -40.0, 1.0,   -6.0,     -45.0, 0.20],   # target running right
    [0.0,   0.30,   0.50, 20.0,  21.0,       0.0,   0.0,   0.0,   -20.0,    0.0,   0.50],   # target lost
]


def test_vectors(p):
    n = p["W1"].shape[1]
    rows = [list(r) for r in TEST_INPUTS]
    if n > 11:                                       # M11b: history ticks (pan, theta_prev, residual_prev, pred_err): fixed pseudo-random, realistic ranges
        rng = np.random.default_rng(11)
        for r in rows:
            for _ in range((n - 11) // 4):
                r += [r[3] + rng.normal(0, 1.0), r[4] + rng.normal(0, 1.0), rng.uniform(-1.5, 1.5), r[8] + rng.normal(0, 0.5)]
    ins = [np.float32(row[:n]).astype(np.float64) for row in rows]   # the float32 values C will see
    return ins, [forward(p, x) for x in ins]


def find_pred(npz_path, pred, config):
    """Predictor parameters the policy was trained with -> (dict, where they came from)."""
    if pred:
        return json.load(open(pred))["pipred"], os.path.basename(pred)
    if config is None:
        here = os.path.join(os.path.dirname(os.path.abspath(npz_path)), "config.json")
        config = here if os.path.exists(here) else None
    if config is None:
        return None, None
    name = json.load(open(config)).get("pred", "tuned.json")      # ResidualEnv default
    d = os.path.dirname(os.path.abspath(config))
    for _ in range(3):                                            # run dir, runs/, rl/
        cand = os.path.join(d, name)
        if os.path.exists(cand):
            return json.load(open(cand))["pipred"], f"{name} (from {os.path.basename(os.path.dirname(os.path.abspath(config)))}/config.json)"
        d = os.path.dirname(d)
    raise SystemExit(f"{config} names pred file {name!r}, not found near it: pass --pred")


def load(path, layout="torch", pred=None, config=None, res_max=None, base=None, require_pred=True):
    data = np.load(path, allow_pickle=False)
    p = {}
    for key in ["W1", "b1", "W2", "b2", "W3", "b3", "obs_mean", "obs_std"]:
        if key not in data:
            raise SystemExit(f"{path}: missing array '{key}'")
        a = np.asarray(data[key], dtype=np.float64)
        if layout == "in_out" and key.startswith("W"):
            a = a.T
        if key.startswith("b"):
            a = a.reshape(-1)
        if not np.all(np.isfinite(a)):
            raise SystemExit(f"{key}: contains NaN/Inf")
        p[key] = a
    n, h1, h2 = p["W1"].shape[1], p["W1"].shape[0], p["W2"].shape[0]
    want = {"W1": (h1, n), "b1": (h1,), "W2": (h2, h1), "b2": (h2,), "W3": (1, h2), "b3": (1,),
            "obs_mean": (n,), "obs_std": (n,)}
    for k, s in want.items():
        if p[k].shape != s:
            raise SystemExit(f"{k}: shape {p[k].shape}, expected {s} (layout={layout})")
    if n not in (8, 11) and not (n > 11 and (n - 11) % 4 == 0):
        raise SystemExit(f"{n} inputs: the firmware builds 8 (standard), 11 (+ predictor) or 11 + 4 per history tick")
    p["res_max"] = float(res_max if res_max is not None else _scalar(data, "res_max", _scalar(data, "RES_MAX", 10.0)))
    p["base"] = str(base or _scalar(data, "base", "pi"))
    if p["base"] not in ("pi", "pipred"):
        raise SystemExit(f"unknown base {p['base']!r}")
    npz_pred = _scalar(data, "pred")                    # rl/to_npz.py stores the JSON in the npz
    if npz_pred:
        npz_pred = json.loads(str(npz_pred))
        npz_pred = npz_pred.get("pipred", npz_pred)
    if pred or config:
        p["pred"], p["pred_source"] = find_pred(path, pred, config)
        if npz_pred and any(abs(float(npz_pred[k]) - float(p["pred"][k])) > 1e-12 for k in PRED_KEYS):
            raise SystemExit(f"{path}: the npz's own 'pred' {npz_pred} differs from {p['pred_source']} "
                             f"{p['pred']}: drop --pred/--config to use the npz's")
    elif npz_pred:
        p["pred"] = {k: npz_pred[k] for k in PRED_KEYS}
        p["pred_source"] = f"npz key 'pred' ({_scalar(data, 'pred_file', 'no file name')})"
    elif require_pred:
        p["pred"], p["pred_source"] = find_pred(path, None, None)
    else:
        p["pred"], p["pred_source"] = None, None
    if require_pred and (n == 11 or p["base"] == "pipred") and p["pred"] is None:
        raise SystemExit(f"{path}: {n} inputs, base {p['base']}: needs the training predictor parameters "
                         "(--pred tuned*.json or --config <run>/config.json)")
    return p


def zeros(n=8, h=32):
    p = {"W1": np.zeros((h, n)), "b1": np.zeros(h), "W2": np.zeros((h, h)), "b2": np.zeros(h),
         "W3": np.zeros((1, h)), "b3": np.zeros(1), "obs_mean": np.zeros(n), "obs_std": np.ones(n),
         "res_max": 10.0, "base": "pi", "pred": None, "pred_source": None}
    return p


def c_float(v):
    """A valid C float literal: 0 -> 0.0f, 1e-05 -> 1e-05f, 0.5 -> 0.5f."""
    text = f"{float(np.float32(v)):.9g}"
    if not any(c in text for c in ".eEn"):
        text += ".0"
    return text + "f"


def c_array(name, a):
    a = np.asarray(a, dtype=np.float32)
    dims = "".join(f"[{d}]" for d in a.shape)
    flat = [c_float(v) for v in a.reshape(-1)]
    lines = []
    if a.ndim == 2:                                     # one {row} per output neuron: [out][in]
        width = a.shape[1]
        for i in range(0, len(flat), width):
            lines.append("    { " + ", ".join(flat[i:i + width]) + " },")
    else:
        for i in range(0, len(flat), 8):
            lines.append("    " + ", ".join(flat[i:i + 8]) + ",")
    return f"static const float {name}{dims} = {{\n" + "\n".join(lines) + "\n};\n"


def render(p, source):
    n, h1, h2 = p["W1"].shape[1], p["W1"].shape[0], p["W2"].shape[0]
    inv_std = 1.0 / np.maximum(np.asarray(p["obs_std"], dtype=np.float64), STD_FLOOR)
    pred = p["pred"] or {"kp": 20, "ki": 40, "L0": 0.075, "alpha": 0.85, "beta": 0.7, "lead": 0.05,
                         "ff": 0.25, "bl": 2, "gamma": 0.2}     # unused (8 inputs, PI base)
    blob = b"".join(np.asarray(p[k], dtype=np.float32).tobytes()
                    for k in ["W1", "b1", "W2", "b2", "W3", "b3", "obs_mean", "obs_std"])
    blob += json.dumps([p["res_max"], p["base"], [pred[k] for k in PRED_ID_KEYS]]).encode()
    pid = zlib.crc32(blob)
    pred_init = ", ".join(f".{k} = {c_float(pred[k])}" for k in PRED_KEYS)
    out = [
        "// GENERATED by host/export_policy.py. Do not edit: re-export instead.",
        f"// source: {source}",
        f"// inputs: {', '.join(OBS_NAMES[:n])}",
        f"// predictor parameters: {p['pred_source'] or 'none (not used by this policy)'}",
        "#pragma once",
        "",
        f"#define POLICY_N_OBS {n}",
        f"#define POLICY_N_H1 {h1}",
        f"#define POLICY_N_H2 {h2}",
        f"#define POLICY_RES_MAX_DEG {c_float(p['res_max'])}",
        f"#define POLICY_OBS_CLIP {c_float(OBS_CLIP)}",
        f"#define POLICY_BASE_PIPRED {1 if p['base'] == 'pipred' else 0}   // base controller: 0 = PI (M5), 1 = PI+pred",
        f"#define POLICY_PRED_PARAMS {{ {pred_init} }}",
        f"#define POLICY_ID 0x{pid:08X}UL",
        "",
        f"#define POLICY_N_TESTS {len(TEST_INPUTS)}",
        "",
        "// The arrays are compiled only into policy.c (it defines POLICY_WEIGHTS_DEFINE_ARRAYS first).",
        "#ifdef POLICY_WEIGHTS_DEFINE_ARRAYS",
        c_array("POLICY_OBS_MEAN", p["obs_mean"]),
        c_array("POLICY_OBS_INV_STD", inv_std),
        c_array("POLICY_W1", p["W1"]),
        c_array("POLICY_B1", p["b1"]),
        c_array("POLICY_W2", p["W2"]),
        c_array("POLICY_B2", p["b2"]),
        c_array("POLICY_W3", p["W3"]),
        c_array("POLICY_B3", p["b3"]),
        "// Self-test: numpy residual (deg) for these inputs; policy_self_test() compares at boot.",
        c_array("POLICY_TEST_IN", np.array(test_vectors(p)[0])),
        c_array("POLICY_TEST_OUT", np.array(test_vectors(p)[1])),
        "#endif",
        "",
    ]
    return "\n".join(out), pid


def forward(p, obs):
    """Reference forward pass (float64, like rl/export_policy.py NumpyPolicy) -> residual in deg."""
    std = np.maximum(p["obs_std"], STD_FLOOR)
    x = np.clip((np.asarray(obs, np.float64) - p["obs_mean"]) / std, -OBS_CLIP, OBS_CLIP)
    h = np.tanh(p["W1"] @ x + p["b1"])
    h = np.tanh(p["W2"] @ h + p["b2"])
    return float(np.clip(p["W3"] @ h + p["b3"], -1, 1)[0] * p["res_max"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("npz", nargs="?", help="trained policy .npz")
    ap.add_argument("-o", "--output", required=True, help="policy_weights.h to write")
    ap.add_argument("--layout", choices=["torch", "in_out"], default="torch",
                    help="weight matrix order in the .npz: torch = [out, in] (default), in_out = [in, out]")
    ap.add_argument("--pred", help="tuned*.json with the predictor parameters used in training")
    ap.add_argument("--config", help="the run's config.json (finds the pred file the run used)")
    ap.add_argument("--res-max", type=float, help="override the residual limit (deg)")
    ap.add_argument("--base", choices=["pi", "pipred"], help="override the base controller")
    ap.add_argument("--zeros", action="store_true", help="write an all-zero placeholder (residual 0, base PI)")
    ap.add_argument("--print-test", action="store_true", help="print the 3 self-test inputs and numpy residuals")
    args = ap.parse_args(argv)

    if args.zeros:
        p, source = zeros(), "placeholder (--zeros): residual is always 0"
    elif args.npz:
        p = load(args.npz, args.layout, args.pred, args.config, args.res_max, args.base)
        source = os.path.basename(os.path.dirname(os.path.abspath(args.npz))) + "/" + os.path.basename(args.npz)
    else:
        ap.error("give a .npz or --zeros")
    if not (0 < p["res_max"] <= 45):
        raise SystemExit(f"res_max {p['res_max']} deg out of range (0, 45]")

    text, pid = render(p, source)
    with open(args.output, "w") as f:
        f.write(text)
    clipped = [k for k, r in enumerate(test_vectors(p)[1]) if abs(r) >= p["res_max"] * (1 - 1e-6)]
    if clipped and not args.zeros:
        print(f"warning: self-test input(s) {clipped} hit the ±{p['res_max']:g} deg clip; "
              "the boot self-test can't see weight errors behind the clip there")
    if args.print_test:
        ins, outs = test_vectors(p)
        n = p["W1"].shape[1]
        print("TEST,k," + ",".join(OBS_NAMES[:n]) + ",residual_deg")
        for k, (x, r) in enumerate(zip(ins, outs)):
            print(f"TEST,{k}," + ",".join(f"{v:.9g}" for v in x) + f",{r:.6f}")
    print(f"wrote {args.output}: id 0x{pid:08X}, {p['W1'].shape[1]} inputs, base {p['base']}, "
          f"res_max {p['res_max']} deg, predictor: {p['pred_source'] or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
