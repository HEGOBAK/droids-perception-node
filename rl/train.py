"""M10 T4: train the residual policy (PPO) in the sim; keep the best checkpoint by validation RMS.
    python3 train.py [--steps 2000000]   -> runs/main/ (best_model.zip, vecnorm.pkl, config.json, pred_params.json), then python3 to_npz.py runs/main
Each 200k steps the model is exported (to_npz.py) and run on validation episodes (seeds 200000+, never the test seeds 300000+)."""
import argparse, json, os, shutil, subprocess, sys, time
import numpy as np
from torch import nn
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize
from sim import ResidualEnv, TRAIN, WIDE, PATHS

CFG = dict(base="pi", res_max=20.0, extra=True, pred="pred_params.json")   # C = residual on the PI (baselines.KP/KI), 11 inputs
OUT = "runs/main"
ap = argparse.ArgumentParser(); ap.add_argument("--steps", type=int, default=2_000_000); ap.add_argument("--chunk", type=int, default=200_000)
ap.add_argument("--gamma", type=float, default=0.98); ap.add_argument("--out", default=OUT); ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--base", default="pi"); ap.add_argument("--hist", type=int, default=0); ap.add_argument("--lowplay", action="store_true"); ap.add_argument("--guard", action="store_true"); ap.add_argument("--err-gate", type=float, nargs=2); ap.add_argument("--still-gate", type=float); ap.add_argument("--res-penalty", type=float, default=0.0); ap.add_argument("--wide", action="store_true"); ap.add_argument("--res-max", type=float, default=20.0); ap.add_argument("--rate-max", type=float); ap.add_argument("--rate-penalty", type=float); ap.add_argument("--reward", default="l1"); ap.add_argument("--fit", action="store_true"); ap.add_argument("--pred", default="pred_params.json"); ap.add_argument("--cal", type=float, default=1.0)
a = ap.parse_args()
if a.reward == "l1":
    print("WARNING (AUDIT 2026-12-24, F8): reward l1 = -|err| but the rig score is RMS. Use --reward sq for new experiments (train_seeds.py does).", file=sys.stderr)
CFG.update(base=a.base, res_max=a.res_max, pred=a.pred)
if a.cal != 1.0: CFG["cal"] = a.cal
if a.hist: CFG["hist"] = a.hist
if a.res_penalty: CFG["res_penalty"] = a.res_penalty
if a.still_gate: CFG["still_gate"] = a.still_gate
if a.guard: CFG["guard"] = True
if a.err_gate: CFG["err_gate"] = a.err_gate
if a.reward != "l1": CFG["reward"] = a.reward
if a.rate_max is not None: CFG["rate_max"] = a.rate_max
if a.rate_penalty is not None: CFG["rate_penalty"] = a.rate_penalty
os.makedirs(a.out, exist_ok=True)
json.dump(CFG, open(f"{a.out}/config.json", "w")); shutil.copy(a.pred, a.out)
RANGES = dict(WIDE, _mode="train", **({"_lowplay": True} if a.lowplay else {})) if a.wide else TRAIN
if a.fit:   # AUDIT R5 best-fit ranges (docs/AUDIT/R5_PREREG.md)
    RANGES = dict(WIDE, _mode="train", backlash=(0.3, 1.8), deadband=(0.2, 1.0), gain=(1.0, 1.4), rig_noise=(0.1, 0.4)); a.wide = True
if a.wide: CFG["wide"] = True
json.dump(CFG, open(f"{a.out}/config.json", "w"))
envs = VecNormalize(DummyVecEnv([lambda: ResidualEnv(**{k: v for k, v in CFG.items() if k != "wide"}, ranges=RANGES) for _ in range(16)]), norm_obs=True, norm_reward=True, clip_obs=10.0, gamma=a.gamma)
policy_kwargs = dict(net_arch=dict(pi=[32, 32], vf=[64, 64]), activation_fn=nn.Tanh, log_std_init=-1.0)
model = PPO("MlpPolicy", envs, n_steps=256, batch_size=1024, n_epochs=10, learning_rate=3e-4, gamma=a.gamma, gae_lambda=0.95,
            policy_kwargs=policy_kwargs, seed=a.seed, verbose=0)

def validate(folder):
    from evaluate import rl_episode
    from baselines import rms
    return float(np.mean([rms(rl_episode(folder, k, 200000 + i, RANGES)) for k in PATHS for i in range(8)]))

best, t0, done = 1e9, time.time(), 0
while done < a.steps:
    model.learn(total_timesteps=a.chunk, reset_num_timesteps=False); done += a.chunk
    ck = f"{a.out}_ck"; os.makedirs(ck, exist_ok=True)
    shutil.copy(a.pred, ck); json.dump(CFG, open(f"{ck}/config.json", "w"))
    model.save(f"{ck}/best_model"); envs.save(f"{ck}/vecnorm.pkl")
    subprocess.run([sys.executable, "to_npz.py", ck], check=True, capture_output=True)
    v = validate(ck)
    print(f"steps {done}  val RMS {v:.3f}  ({(time.time()-t0)/60:.1f} min)", flush=True)
    if v < best:
        best = v
        for f in os.listdir(ck): shutil.copy(os.path.join(ck, f), os.path.join(a.out, f))
        print(f"  new best at {done}", flush=True)
print(f"T4: {done} steps, {(time.time()-t0)/60:.1f} min, best val RMS {best:.3f}")
