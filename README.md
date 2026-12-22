# ESP32-S3 visual tracking and stabilization

I built a camera tracker for Triton Droids onboarding. An ESP32-S3 locates a red target, an SG90 servo pans the camera, and an MPU6050 gyroscope measures rotation of the base. My question was how to keep the target centered when the base moves faster than the camera can update.

**With gyro compensation, mean RMS tracking error fell from 0.075 to 0.022** in normalized image coordinates across three runs per setting. [Trial results](results/M5/b6-analysis.txt) · [Control loop](firmware/main/exercises/m5/control.c) · [Test procedure](MY_WORKLOG.md)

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

The viewer and data refresh utility were prepared with OpenAI Codex from the recorded trials.

## Implementation and lab notes

- [ESP-IDF firmware](firmware/main/exercises/m5/) and [yaw compensation](firmware/main/exercises/m5/base_yaw.c)
- [Build notes, calibration and debugging](MY_WORKLOG.md)
- [Onboarding guide](START_HERE.md) and [original exercises](Learning/)

The published measurements above cover the M5 hardware build. The learning guide also describes later exercises.
