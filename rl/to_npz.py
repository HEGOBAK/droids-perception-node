"""Trained SB3 model -> policy.npz (the format host/export_policy.py reads), checked against SB3.

    python3 to_npz.py runs/main                            # -> runs/main/policy.npz
    python3 to_npz.py runs/main --header ../firmware/main/exercises/m11/policy_weights.h
        (the header is written by the firmware exporter, host/export_policy.py)

policy.npz (PyTorch order, weight = [out, in]; N = 8 or 11 inputs):
    W1 (32, N) b1 (32,)   W2 (32, 32) b2 (32,)   W3 (1, 32) b3 (1,)
    obs_mean (N,) obs_std (N,)   res_max ()   base ('pi' | 'pipred')   extra (bool)
    pred (JSON text: the predictor parameters the policy was trained with)   pred_file (its file name)
The network (exactly what m11/policy.c computes):
    x = clip((obs - obs_mean) / obs_std, -10, 10)
    h1 = tanh(W1 x + b1);  h2 = tanh(W2 h1 + b2)
    residual_deg = res_max * clip(W3 h2 + b3, -1, 1)
The run folder must also keep config.json and pred_params.json: the firmware exporter takes the
predictor parameters from there (the extra inputs depend on them).
"""
import argparse
import json
import os
import pickle
import subprocess
import sys

import numpy as np


class NumpyPolicy:
    """The policy in plain numpy (what the ESP32 computes)."""

    def __init__(self, path):
        z = np.load(path)
        self.p = {k: z[k] for k in z.files}

    def residual(self, obs):
        p = self.p
        x = np.clip((np.asarray(obs, np.float64) - p["obs_mean"]) / p["obs_std"], -10, 10)
        h = np.tanh(p["W1"] @ x + p["b1"])
        h = np.tanh(p["W2"] @ h + p["b2"])
        return float(p["res_max"] * np.clip(p["W3"] @ h + p["b3"], -1, 1)[0])


def pred_of(run, cfg):
    """The predictor parameters this run was trained with (the copy in the run folder first)."""
    from baselines import load_pred
    copy = os.path.join(run, cfg["pred"])
    return json.load(open(copy))["pipred"] if os.path.exists(copy) else load_pred(cfg["pred"])


def export(run):
    from stable_baselines3 import PPO
    model = PPO.load(os.path.join(run, "best_model"), device="cpu")
    with open(os.path.join(run, "vecnorm.pkl"), "rb") as f:
        vecnorm = pickle.load(f)                         # the running mean/var used to scale the inputs
    cfg = json.load(open(os.path.join(run, "config.json")))
    layers = [m for m in model.policy.mlp_extractor.policy_net if hasattr(m, "weight")] + [model.policy.action_net]
    W = [l.weight.detach().numpy().astype(np.float64) for l in layers]
    b = [l.bias.detach().numpy().astype(np.float64) for l in layers]
    out = os.path.join(run, "policy.npz")
    np.savez(out, W1=W[0], b1=b[0], W2=W[1], b2=b[1], W3=W[2], b3=b[2], obs_mean=vecnorm.obs_rms.mean,
             obs_std=np.sqrt(vecnorm.obs_rms.var + vecnorm.epsilon), res_max=cfg["res_max"],
             RES_MAX=cfg["res_max"], base=cfg["base"], extra=cfg["extra"],
             pred=json.dumps(pred_of(run, cfg)), pred_file=cfg["pred"])      # self-contained: predictor inside
    return out, model, vecnorm, cfg


def verify(npz, model, vecnorm, cfg, ticks=400):
    """Largest |numpy - SB3| residual (deg) on real observations from 5 episodes."""
    from sim import ResidualEnv, PATHS
    pol, worst = NumpyPolicy(npz), 0.0
    for k, kind in enumerate(PATHS):
        env = ResidualEnv(**{k: v for k, v in cfg.items() if k != "wide"})
        obs, _ = env.reset(options={"kind": kind, "seed": 900 + k})
        for _ in range(ticks):
            action, _ = model.predict(vecnorm.normalize_obs(obs), deterministic=True)
            worst = max(worst, abs(cfg["res_max"] * float(action[0]) - pol.residual(obs)))
            obs, *_ = env.step(action)
    return worst


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="training run folder (best_model.zip, vecnorm.pkl, config.json)")
    ap.add_argument("--header", help="also write policy_weights.h with the firmware exporter")
    ap.add_argument("--exporter", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host", "export_policy.py"))
    a = ap.parse_args(argv)
    npz, model, vecnorm, cfg = export(a.run)
    worst = verify(npz, model, vecnorm, cfg)
    print(f"{npz}: max |numpy - SB3| = {worst:.1e} deg  {'OK' if worst < 1e-5 else 'MISMATCH!'}")
    if a.header:
        subprocess.run([sys.executable, a.exporter, npz, "-o", a.header], check=True)
    return worst


if __name__ == "__main__":
    main()
