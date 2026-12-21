# Droids: learning-augmented control on deliberately cheap hardware

*Project summary for research/internship search (Tsinghua summer research, robotics/embedded-AI companies and startups). Written 2026-12-21 from the project logs (`Learning/M7-M11.md`, `results/`, `rl/`). Results are stated as measured, including the negative ones.*

## One-line pitch
A hand-built pan-tracking camera rig (ESP32-S3, SG90 servo, ~7 fps camera, MEMS IMU, about $30 of parts) is used to ask a single question: **how far can software and learning push cheap hardware past its usual limits, with no hardware upgrades?** The stack is layered: PI controller → model-based target predictor → small, bounded reinforcement-learning residual running on the microcontroller.

## Hardware and constraints (fixed on purpose)
- ESP32-S3 (240 MHz class, no GPU), OV-class camera at 160x120, about 135 ms per frame plus about 60 ms screen/compositor delay on the test bench.
- SG90 hobby servo: about 2-4 deg of gear play, deadband, 66 ms effective dead time, 150 deg/s slew limit set in firmware.
- 50 Hz control loop in C (ESP-IDF), IMU at 100 Hz, binary telemetry link to a laptop with CRC-checked frames.

## What was built (milestones M5-M11)
1. **Closed-loop PI tracker** on the red-dot target; tuned for stability (8/120, deadband) after a measured limit cycle on a still target.
2. **Binary telemetry protocol** (25-byte sample frames, text frames, debug frames), host parser with unit tests, clock-offset estimation.
3. **System identification of the rig** (step, reversal, poke tests): servo gain, deadband/backlash, dead time, camera latency, IMU lag, field of view.
4. **Classical predictor**: alpha-beta-gamma filter on the world bearing (camera angle + IMU pan at exposure time), predictive error into its own PI with feed-forward and a backlash push. Pure C, host-tested.
5. **Simulator** fitted to the rig (system-ID parameters, domain randomisation) and **PPO residual policy** training (Stable-Baselines3, 32-32 tanh MLP).
6. **Policy on the ESP32**: exported to a generated C header, forward pass in plain C (0.5 ms per call, 0.85 ms worst case at 50 Hz), boot self-test, and an on-board debug frame that proves the C inputs/outputs match numpy (max difference 4.6e-06 deg over 726 frames).
7. **Pre-registered hardware experiment**: protocol and hash committed before any trial; randomised paired blocks; one-sided Wilcoxon with Holm correction; bootstrap CIs; safety cutoffs in firmware.

## Results so far (honest)
**Hardware, 72 paired trials (PID vs predictor vs standalone-ish RL on PI), drift-corrected RMS tracking error, degrees:**
- Predictor beats plain PI: median paired difference **-1.56 deg [-2.81, -1.44], Holm p = 0.0056** (sine 5.3 -> 2.0 deg, random 3.0 -> 1.6 deg).
- First RL policy (residual on PI, +-20 deg bound) did **not** beat the predictor: **+0.21 deg [-0.12, +0.39], p = 0.74**. It also dithered the servo command at the slew limit (command travel 100-135 deg/s vs 23-34 for the predictor). The same dithering appeared in the simulator, so it was a property of the policy, not a porting bug.
- Lesson recorded in the logs: a learned policy can buy its simulated score with behaviour that is unacceptable on real hardware; safety cutoffs and travel metrics must be part of the evaluation, not an afterthought.

**Redesign in progress (sim gates passed, hardware not yet run at time of writing):** RL as a *bounded residual on top of PI + predictor* (+-3 deg, 0.5 deg/tick rate limit, fade-out when the target is still), trained with wide domain randomisation (play, delay, gain, field of view, boresight) and 4 ticks of observation/action history for implicit system identification, evaluated on held-out rig parameter sets and on replays of the 72 real logged target paths. Simulator results: held-out setups pooled **-0.38 deg [-0.56, -0.17]**, fitted rig -0.58 deg, still target unchanged, servo travel about 1.1-1.3x the predictor; replay at -30% play, previously +26..+39% worse on random paths, now -15..-25%. Caveats: the policy was picked from 6 candidates using the replay gate, and the simulator has been optimistic about RL before, so hardware may show a tie. A second physical placement without re-tuning is pre-registered as the generalisation test.

## Skills demonstrated (for applications)
- **Embedded systems:** ESP-IDF C, real-time 50 Hz loop with timing budgets, FreeRTOS tasks/queues, UART binary protocol with CRC, hardware-in-the-loop debugging, safe-by-default firmware (watchdog-style cutoffs, servo limp mode).
- **Control and estimation:** PI design and anti-windup, deadband/backlash compensation, alpha-beta-gamma tracking, latency compensation, system identification.
- **ML/RL engineering:** simulator fitting and domain randomisation, PPO residual learning, sim-to-real gap analysis, held-out-setup generalisation tests, exporting a neural policy to microcontroller C with numerical parity checks.
- **Experimental method:** pre-registration (committed protocol), paired randomised trials, non-parametric tests with multiple-comparison correction, bootstrap CIs, reporting null and negative results.
- **Tooling:** Python (NumPy, Stable-Baselines3, pygame test bench), pytest, git, reproducible logs.

## How to talk about it
- *Research framing (e.g. a Tsinghua lab):* "Can learned residuals generalise across rig placements for low-cost visual servoing under heavy latency and actuator nonlinearity, without re-tuning?" Related areas: sim-to-real RL, residual policy learning, system-identification-based adaptation (RMA-style), learning-based compensation for backlash and latency.
- *Company/startup framing:* low-cost robotics, embedded ML, camera gimbals, drones, consumer devices where hardware cost is the constraint.
- Strongest honest claims: (1) a model-based predictor gave a statistically supported, large improvement on a $30 rig; (2) the first learned policy was rigorously shown not to help and to have a hardware cost; (3) the project has the infrastructure to test the redesigned policy and its generalisation properly.

## Repository map
`firmware/` ESP32 code (M7-M11) · `host/` telemetry, test bench, trial runner, analysis · `rl/` simulator, training, gates · `docs/protocol*.json` pre-registered protocols · `Learning/` per-milestone write-ups · `results/` raw trial logs.
