"""Multi-seed driver for a fair RL retest (AUDIT 2026-12-24). One call = N independent trainings of the SAME configuration, nothing tuned between seeds.
    python3 train_seeds.py NAME [--seeds 3] [--steps 1200000] [-- <extra train.py flags>]
Writes runs/NAME_s0, NAME_s1, ...; defaults are the RMS-matched ones (--fit --reward sq). The seed list is fixed by --seeds, not chosen by results.
Selection rule to pre-register BEFORE running: report ALL seeds (mean and worst), never only the best one; each checkpoint was already chosen by validation seeds 200000+
(train.py), the test seeds 300000+ are touched once, by the evaluation script, for all seeds.
Needs torch + stable-baselines3 (not installed in the audit container, so this was only syntax-checked there)."""
import argparse, subprocess, sys
ap = argparse.ArgumentParser(); ap.add_argument("name"); ap.add_argument("--seeds", type=int, default=3); ap.add_argument("--steps", type=int, default=1_200_000)
a, extra = ap.parse_known_args()
extra = [x for x in extra if x != "--"]
if a.seeds < 3: sys.exit("a fair retest needs >= 3 seeds (audit)")
for s in range(a.seeds):
    cmd = [sys.executable, "train.py", "--fit", "--reward", "sq", "--steps", str(a.steps), "--seed", str(s), "--out", f"runs/{a.name}_s{s}", *extra]
    print(" ".join(cmd), flush=True); subprocess.check_call(cmd)
