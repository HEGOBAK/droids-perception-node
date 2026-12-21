"""M12: supervised error model on REAL rig logs -> a 27-input residual policy in the existing M11 format (policy.npz), exported by host/export_policy.py.

Target: the residual that would have cancelled PRED's systematic error `delta` s ahead:  c = clip(S * eps(t + delta), +-3)  (eps = drift-corrected bearing - pan, from the screen log).
Inputs: exactly the 27 firmware observations rebuilt from the logged samples (replay of PIPred on the logged frames); the columns the logs cannot supply faithfully
(theta_prev, pan_rate, residual_prev; their first-layer weights are zeroed) are masked, so the closed loop cannot shift them.
Split: train = PRED trials of M11a (results/M11), the PRED variance run, the smoke runs; HELD OUT = the pre-registered placement-1 session results/M11b (PRED trials; never used to fit).
    python3 fit_error_model.py runs/h1
"""
import glob, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "..", "host")]
import replay_rig_inputs as rr
from baselines import PIPred, load_pred
from analyze_sysid import Log
from analyze_tracking import bearing_at
ROOT = os.path.join(HERE, "..")
DELTA, S, RES_MAX, HIST = float(os.environ.get("FEM_DELTA", 0.12)), 0.6, 3.0, 4
MASK = [4, 6] + [11 + 4 * k + j for k in range(HIST) for j in (1, 2)]            # theta_prev, pan_rate, hist theta, hist residual

def trial(f):
    S_ = rr.load(f); l = Log(f); run = l.fphase == "run"
    t = np.array([d["time_s"] for d in S_]); pan = np.array([d["pan"] for d in S_]); th = np.array([d["theta_cmd"] for d in S_])
    c = PIPred(**load_pred()); cap = -1.0; la = 1e9; fe = 0.0; va = False; e_prev = e_now = 0.0; last_cap = -1.0; obs = []; hist = [[0.0] * 4 for _ in range(HIST)]
    for i, d in enumerate(S_):
        now, age = d["time_s"], d["frame_age_ms"]
        if age < la - 1: cap = now - age / 1000.0; fe = d["e"]; va = bool(d["target_valid"])
        la = age
        if cap != last_cap: e_prev, e_now, last_cap = e_now, (fe if va else 0.0), cap
        I = c.I                                                        # BEFORE this tick's update, like the firmware obs[5] (Ip)
        fresh = va and bool(d["target_fresh"])
        c.track({"now": now, "frame": (cap, fresh, fe), "pan_meas": d["pan"], "pan_rate": 0.0})
        f = c.features(now, d["pan"]); agef = min(now - cap, 0.5) if cap >= 0 else 0.5
        o = [e_now, e_prev, agef, d["pan"], th[i - 1] if i else 0.0, I, 0.0, 1.0 if fresh else 0.0, f[0], f[1], f[2]] + [x for r in hist for x in r]
        obs.append(o); hist = hist[1:] + [[d["pan"], th[i - 1] if i else 0.0, 0.0, f[0]]]
    obs = np.array(obs, np.float64)
    err = bearing_at(l.ft, l.fb, l.to_host(t)) - pan
    t0 = l.to_device(l.ft[run][[0]])[0]; k = (t > t0 + 3) & (t < t0 + 30)
    err = err - np.polyval(np.polyfit(t[k], err[k], 1), t)
    n = int(round(DELTA / 0.02)); idx = np.where(k)[0]; idx = idx[idx + n < len(t)]
    return obs[idx], err[idx + n]

def load_set(files):
    X, Y, G = [], [], []
    for j, f in enumerate(files):
        try: x, y = trial(f)
        except Exception as ex: print("skip", f, ex); continue
        X.append(x); Y.append(y); G += [j] * len(y)
    return np.vstack(X), np.concatenate(Y), np.array(G)

if __name__ == "__main__":
    import torch
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); torch.manual_seed(0); np.random.seed(0)
    R = lambda p: sorted(glob.glob(os.path.join(ROOT, p)))
    train = R("results/M11/B0*-PRED.csv") + R("results/M11/P1-*-PRED.csv") + R("results/M11b_pred_var/B0*-PRED.csv") + R("results/M11b_smoke/B0*-PRED.csv") + R("results/M11b_smoke_*/B0*-PRED.csv")
    test = R("results/M11b/B0*-PRED.csv")
    print("train trials", len(train), "held-out trials", len(test))
    Xa, Ya, Ga = load_set(train); Xb, Yb, Gb = load_set(test)
    keep = [i for i in range(Xa.shape[1]) if i not in MASK]
    mu = np.zeros(Xa.shape[1]); sd = np.ones(Xa.shape[1]); mu[keep] = Xa[:, keep].mean(0); sd[keep] = Xa[:, keep].std(0) + 1e-6
    norm = lambda X: np.clip((X - mu) / sd, -10, 10); mask = np.ones(Xa.shape[1]); mask[MASK] = 0.0
    A = torch.tensor(norm(Xa) * mask, dtype=torch.float32); B = torch.tensor(norm(Xb) * mask, dtype=torch.float32)
    ya = torch.tensor(np.clip(S * Ya, -RES_MAX, RES_MAX) / RES_MAX, dtype=torch.float32)
    trials = np.unique(Ga); rng = np.random.default_rng(0); vt = set(rng.choice(trials, max(len(trials) // 6, 1), replace=False)); vm = torch.tensor([g in vt for g in Ga])
    net = torch.nn.Sequential(torch.nn.Linear(A.shape[1], 32), torch.nn.Tanh(), torch.nn.Linear(32, 32), torch.nn.Tanh(), torch.nn.Linear(32, 1))
    opt = torch.optim.Adam(net.parameters(), 1e-3, weight_decay=float(os.environ.get("FEM_WD", 1e-3))); best = (1e9, None); tr = torch.where(~vm)[0]; va = torch.where(vm)[0]
    for ep in range(400):
        p = tr[torch.randperm(len(tr))]
        for i in range(0, len(p), 256):
            b = p[i:i + 256]; loss = ((net(A[b]).squeeze(-1) - ya[b]) ** 2).mean(); opt.zero_grad(); loss.backward(); opt.step()
        with torch.no_grad(): v = ((net(A[va]).squeeze(-1) - ya[va]) ** 2).mean().item()
        if v < best[0]: best = (v, {k: x.clone() for k, x in net.state_dict().items()})
    net.load_state_dict(best[1]); W = [m.weight.detach().numpy().astype(np.float64) for m in net if hasattr(m, "weight")]; b_ = [m.bias.detach().numpy().astype(np.float64) for m in net if hasattr(m, "bias")]
    W[0] = W[0] * mask[None, :]                                      # masked columns can never act
    pred = json.load(open(os.path.join(HERE, "pred_params.json")))
    np.savez(os.path.join(out, "policy.npz"), W1=W[0], b1=b_[0], W2=W[1], b2=b_[1], W3=W[2], b3=b_[2], obs_mean=mu, obs_std=sd, res_max=RES_MAX, base="pipred", extra=True, pred=json.dumps(pred["pipred"]), pred_file="pred_params.json")
    json.dump({"base": "pipred", "res_max": RES_MAX, "extra": True, "pred": "pred_params.json", "hist": HIST, "supervised": True, "delta_s": DELTA, "scale": S, "train_trials": len(train), "heldout": "results/M11b PRED"}, open(os.path.join(out, "config.json"), "w"), indent=1)
    json.dump(pred, open(os.path.join(out, "pred_params.json"), "w"), indent=1)
    from to_npz import NumpyPolicy
    pol = NumpyPolicy(os.path.join(out, "policy.npz")); pb = np.array([pol.residual(x) for x in Xb]) / S                  # predicted eps (deg), via the exact deployed forward pass
    for nm, X, Y in (("held-out (placement-1 session)", Xb, Yb),):
        r0 = np.sqrt(np.mean((Y - Y.mean()) ** 2)); r1 = np.sqrt(np.mean((Y - np.clip(pb, -RES_MAX / S, RES_MAX / S)) ** 2))
        print(f"{nm}: RMS of eps(t+{DELTA}s) {r0:.2f} -> {r1:.2f} after subtracting the model ({100 * (r1 / r0 - 1):+.0f} %); residual |c| mean {np.abs(pb * S).mean():.2f} deg, fraction > 0.25 deg {np.mean(np.abs(pb * S) > 0.25):.2f}")
