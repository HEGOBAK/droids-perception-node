# ESP32-S3 visual tracking and stabilization

A small camera on a hobby servo that keeps a moving target centered. It runs entirely on an ESP32-S3 and cheap parts: an SG90 servo, an MPU6050 motion sensor and a camera that delivers about seven frames per second. I started it for Triton Droids onboarding.

**The problem:** each camera frame is already about 0.1 s old when the controller first uses it, and the servo adds its own delay and slack. A plain controller therefore always trails a moving target.

**The main result:** adding a predictor, which estimates where the target is now instead of where it was last seen, cut tracking error from 5.0° to 2.4° on a moving dot, on the real rig.

![Camera direction against the target, with and without the predictor](figures/tracking_pi_vs_predictor.png)

*Real rig data: the second of three runs per controller. Target moving ±15° at 0.25 Hz; each run's constant sensor offset removed. [Raw logs](https://github.com/HEGOBAK/droids-perception-node/tree/claude/project-thread-fkfjka/results/M10) · [Write-up](https://github.com/HEGOBAK/droids-perception-node/blob/claude/project-thread-fkfjka/Learning/M10.md)*

## Results

| Question | Answer on the real hardware |
|---|---|
| Does gyro compensation help when the base is turned? | **Yes.** Mean error 0.075 → 0.022 in normalized image units, 3 runs each. [Details below](#hardware-comparison) |
| Does prediction beat a plain PI controller? | **Yes.** 5.0° → 2.4° on a smooth path, 1.8° → 1.2° on a random one, 3 runs each. It also holds when scored only by what the camera saw: 3.9° → 1.6° and 1.5° → 1.0°. |
| Does retuning the predictor help further? | **A little.** 0.15° to 0.19° better in three experiments, the last with the screen moved farther away. Scored by the camera alone, the gain is 0.03° to 0.17° and unclear in the first experiment. It also missed the still-target check in the second experiment, though it passed in the third. [Last experiment](https://github.com/HEGOBAK/droids-perception-node/blob/claude/project-thread-fkfjka/docs/AUDIT/R8_RESULT.md) |
| Does a small neural network beat the retuned predictor? | **Not shown.** It won the first experiment, then failed to repeat as a general gain. [Repeat experiment](https://github.com/HEGOBAK/droids-perception-node/blob/claude/project-thread-fkfjka/docs/AUDIT/R7_RESULT.md) |
| Does a learned correction on the servo command help? | **No.** Two reinforcement learning versions and one model trained on rig recordings gave no gain. One was about 10% worse. |

## What failed, and why it matters

- **The simulator was too optimistic.** It promised that reinforcement learning would cut error by 30 to 40%. The rig showed no gain, and the promise disappeared once the simulator was corrected. After that, only rig results counted.
- **The neural network's first win did not hold.** A 13% improvement looked convincing until a second experiment used new paths. Hypotheses and pass marks were written down before these experiments, so the miss is reported as a miss.
- **The servo trembled on a still target.** Ignoring errors under 0.5° took it from 30 corrections per second to none.

**Limits:** one rig, one target type and two screen positions. The motion sensor used for scoring is also used by the predictor, which is why the camera-only score is given as a cross-check.

## How AI was used

I set the goal and the rules of evidence, built and operated the rig, and decided what counted as proof: real hardware over simulation, and no help from the laptop while the rig runs. I wrote the first build's firmware (M0 to M5) myself with Claude's help. From the telemetry milestone (M7) on, Claude wrote most of the firmware, simulator and analysis, and designed the predictor and most of the experiments under that direction. OpenAI Codex prepared the trial viewer.

## Where things are

- **This branch:** the first build (M0 to M5), with a stationary target and a hand-turned base. The rest of this page covers it.
- **[Experiments branch](https://github.com/HEGOBAK/droids-perception-node/tree/claude/project-thread-fkfjka):** the predictor, learning experiments, raw logs and write-ups (M7 onward). Its README is an early plan; start with [the predictor write-up](https://github.com/HEGOBAK/droids-perception-node/blob/claude/project-thread-fkfjka/Learning/M10.md) or [the audit of the negative results](https://github.com/HEGOBAK/droids-perception-node/blob/claude/project-thread-fkfjka/docs/AUDIT/AUDIT.md).

---

# The first build: gyro compensation (M5)

The question was how to keep the target centered when the base moves faster than the camera can update. [Trial results](results/M5/b6-analysis.txt) · [Control loop](firmware/main/exercises/m5/control.c) · [Test procedure](MY_WORKLOG.md)

**[Download the interactive trial viewer](https://raw.githubusercontent.com/HEGOBAK/droids-perception-node/main/demo/Bench_Review.html)** · Save the HTML file and open it in a browser. It works offline. Select a run or move the startup cutoff to see which parts of the trace drive the result. The recorded analysis excludes the first second.

## Why the control loop runs separately

The camera delivered about seven frames per second in the tracking test. Waiting for each frame would make the servo response depend on image processing time. The perception task instead overwrites a one-element queue. Every 20 ms, the control task reads the latest observation and uses gyro feedback to compensate for base motion between frames.

A separate [72-second timing test](results/M5/b3-timing.txt) recorded a mean control period of 20.001 ms and zero cycles over 25 ms. This measures scheduling. The tracking experiment below measures how well the system held the target.

## Hardware comparison

I held the PI gains fixed and rotated the base roughly 20° left and back with the target stationary. The first second of each run was excluded. Error is the horizontal distance from the image center divided by half the frame width.

| Gyro compensation | Runs | Mean RMS error | Mean peak absolute error |
|---|---:|---:|---:|
| Off | 3 | 0.075 | 0.230 |
| On | 3 | 0.022 | 0.068 |

| Without compensation | With compensation |
|---|---|
| ![First uncompensated run](figures/M5/b6-stab-off-1.png) | ![First compensated run](figures/M5/b6-stab-on-1.png) |

The plots show the first run of each condition. The table includes all six. These were hand-driven turns at one setup. In a separate static check, the error stayed inside the target band but one control tick saturated, so the strict no-saturation check failed.

## Reproduce the analysis

From the repository root with Python and Matplotlib installed, run the [analysis script](host/analyze_m5.py) on the [recorded logs](results/M5/).

```sh
python3 host/analyze_m5.py results/M5/b6-*.txt
```

The [offline viewer](demo/Bench_Review.html) embeds the six rotating-base logs. To refresh its data, run `python3 demo/refresh.py` from the repository root. The viewer averages per-run RMS values before rounding. The different runs share a time origin, but their hand-driven turns are not synchronized.

## Implementation and lab notes

- [ESP-IDF firmware](firmware/main/exercises/m5/) and [yaw compensation](firmware/main/exercises/m5/base_yaw.c)
- [Build notes, calibration and debugging](MY_WORKLOG.md)
- [Onboarding guide](START_HERE.md) and [original exercises](Learning/)
