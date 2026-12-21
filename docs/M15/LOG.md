# M15 research log (append-only; every entry timestamped, dead ends included)

Format per entry: time, hypothesis, pre-registration commit, code, data paths, result, decision.

## 2026-12-22 (session clock) - setup
* Context: M14 gate 2a (docs/M14/GATE2A_RESULT.md) killed the velocity-sensing barrier: a perfect velocity oracle gains PI+PRED only 0.09 deg. Bottleneck hypothesised to be the actuator (backlash, deadband, rev gain 1.26, dead time, slew).
* M15 hypothesis H1: an inner loop on the IMU (classic backlash inverse / inner PI, or a small network trained on commanded-vs-IMU angle) improves PI+PRED tracking. A network only counts as ML result if it beats the classic baseline.
* Integrity rules: pre-registrations committed before runs; train/test seeds separate; Mac ground truth only for labels/evaluation; every attempt logged; no relaxing of a pre-registered rule without disclosure.
* Env: sim venv rebuilt at scratchpad (python3.12 + numpy + gymnasium); project .venv lacks gymnasium.
* Gate 1 pre-registration committed: 4f58a13 (docs/M15/GATE1_PREREG.md). Next: write rl/m15_gate1.py, tune O1 on train seeds 400000-400039, then single test run on 500000-500199.
