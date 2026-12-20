"""SKETCH: train the residual policy with PPO. Fill in the TODOs yourself (the guide explains each one).
Run:  python3 train_sketch.py      -> runs/main/  then  python3 to_npz.py runs/main
"""
import json, os, shutil
from torch import nn
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize
from sim import ResidualEnv

OUT = "runs/main"
CFG = dict(base="pi", res_max=20.0, extra=True, pred="pred_params.json")   # C = residual on the M5 PI, 11 inputs

os.makedirs(OUT, exist_ok=True)
json.dump(CFG, open(f"{OUT}/config.json", "w"))
shutil.copy("pred_params.json", OUT)                  # the firmware exporter needs the predictor parameters

# 16 simulated rigs side by side. VecNormalize scales every input to mean 0 / std 1 and clips at +-10
# (policy.c does the same with obs_mean/obs_std). It also scales the reward, which helps PPO.
envs = VecNormalize(DummyVecEnv([lambda: ResidualEnv(**CFG) for _ in range(16)]),
                    norm_obs=True, norm_reward=True, clip_obs=10.0, gamma=0.98)

# TODO 1: the policy network must fit on the ESP32: 2 hidden layers of 32, tanh. (The value network
#         is only used for training, it can be bigger: 64, 64.)
policy_kwargs = dict(net_arch=dict(pi=[32, 32], vf=[64, 64]), activation_fn=nn.Tanh, log_std_init=-1.0)

# TODO 2: gamma = how far ahead the policy cares. 0.98 at 50 Hz is about 1 s. Try 0.95 / 0.99 and compare.
model = PPO("MlpPolicy", envs, n_steps=256, batch_size=1024, n_epochs=10, learning_rate=3e-4,
            gamma=0.98, gae_lambda=0.95, policy_kwargs=policy_kwargs, seed=0, verbose=1)

# TODO 3: how many steps? Watch ep_rew_mean in the printout; it levels off after about 1-2 million
#         steps (3-6 min). Better: every 100k steps run evaluate.py-style episodes and keep the best model.
#         Hint: SB3's EvalCallback with an eval env that is ALSO wrapped in VecNormalize(training=False,
#         norm_reward=False), whose obs_rms you copy from `envs` before each evaluation. When it saves a new
#         best_model.zip, save vecnorm.pkl at the same moment (callback_on_new_best): a best model with the
#         LAST vecnorm sees wrongly scaled inputs. This sketch just saves both at the end.
model.learn(total_timesteps=2_000_000)

model.save(f"{OUT}/best_model")
envs.save(f"{OUT}/vecnorm.pkl")                      # obs_mean / obs_std come from here
print("saved", OUT)
