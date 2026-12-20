# M11 secondary (descriptive)

trials: 72

| path | ctrl | n | RMS med | SD med | travel deg/s med | min valid % |
|---|---|---:|---:|---:|---:|---:|
| still8 | PID | 6 | 1.25 | 0.20 | 0 | 100 |
| still8 | PRED | 6 | 1.09 | 0.17 | 0 | 100 |
| still8 | RL | 6 | 2.30 | 0.62 | 135 | 100 |
| sine15 | PID | 6 | 5.26 | 5.22 | 15 | 100 |
| sine15 | PRED | 6 | 1.97 | 1.91 | 34 | 100 |
| sine15 | RL | 6 | 2.65 | 2.65 | 116 | 100 |
| rand1 | PID | 6 | 3.19 | 3.18 | 8 | 100 |
| rand1 | PRED | 6 | 1.75 | 1.57 | 26 | 100 |
| rand1 | RL | 6 | 1.71 | 1.58 | 112 | 100 |
| rand2 | PID | 6 | 2.89 | 2.77 | 7 | 100 |
| rand2 | PRED | 6 | 1.45 | 1.41 | 23 | 100 |
| rand2 | RL | 6 | 1.66 | 1.61 | 103 | 100 |

| path | pair (A - B) | metric | n | median A-B | 95 % CI |
|---|---|---|---:|---:|---|
| still8 | RL - PRED | rms | 6 | +1.00 | [-1.65, +2.24] |
| still8 | RL - PRED | sd | 6 | +0.42 | [-1.45, +0.69] |
| still8 | RL - PRED | travel | 6 | +134.28 | [+121.90, +139.93] |
| still8 | PRED - PID | rms | 6 | +0.18 | [-0.70, +2.60] |
| still8 | PRED - PID | sd | 6 | -0.04 | [-0.27, +1.59] |
| still8 | PRED - PID | travel | 6 | +0.00 | [+0.00, +2.14] |
| still8 | RL - PID | rms | 6 | +0.96 | [+0.73, +1.99] |
| still8 | RL - PID | sd | 6 | +0.45 | [-0.14, +0.63] |
| still8 | RL - PID | travel | 6 | +135.35 | [+122.83, +140.07] |
| sine15 | RL - PRED | rms | 6 | +0.61 | [+0.10, +1.05] |
| sine15 | RL - PRED | sd | 6 | +0.66 | [+0.38, +1.06] |
| sine15 | RL - PRED | travel | 6 | +83.16 | [+66.64, +92.48] |
| sine15 | PRED - PID | rms | 6 | -3.17 | [-3.45, -2.80] |
| sine15 | PRED - PID | sd | 6 | -3.24 | [-3.36, -2.99] |
| sine15 | PRED - PID | travel | 6 | +18.76 | [+18.07, +19.45] |
| sine15 | RL - PID | rms | 6 | -2.68 | [-2.77, -2.21] |
| sine15 | RL - PID | sd | 6 | -2.57 | [-2.72, -2.19] |
| sine15 | RL - PID | travel | 6 | +101.33 | [+85.93, +111.31] |
| rand1 | RL - PRED | rms | 6 | +0.07 | [-3.13, +0.28] |
| rand1 | RL - PRED | sd | 6 | +0.05 | [-0.83, +0.32] |
| rand1 | RL - PRED | travel | 6 | +86.77 | [+60.63, +94.42] |
| rand1 | PRED - PID | rms | 6 | -1.53 | [-1.61, +1.59] |
| rand1 | PRED - PID | sd | 6 | -1.62 | [-1.75, -0.94] |
| rand1 | PRED - PID | travel | 6 | +17.95 | [+16.21, +18.48] |
| rand1 | RL - PID | rms | 6 | -1.42 | [-1.66, -1.25] |
| rand1 | RL - PID | sd | 6 | -1.59 | [-1.77, -1.41] |
| rand1 | RL - PID | travel | 6 | +103.96 | [+77.64, +112.86] |
| rand2 | RL - PRED | rms | 6 | +0.18 | [-1.75, +0.26] |
| rand2 | RL - PRED | sd | 6 | +0.13 | [-0.20, +0.23] |
| rand2 | RL - PRED | travel | 6 | +80.14 | [+52.58, +105.55] |
| rand2 | PRED - PID | rms | 6 | -1.44 | [-1.81, +1.00] |
| rand2 | PRED - PID | sd | 6 | -1.36 | [-1.49, -0.65] |
| rand2 | PRED - PID | travel | 6 | +16.03 | [+14.79, +17.60] |
| rand2 | RL - PID | rms | 6 | -1.25 | [-1.56, -0.75] |
| rand2 | RL - PID | sd | 6 | -1.21 | [-1.28, -0.86] |
| rand2 | RL - PID | travel | 6 | +96.57 | [+68.54, +121.58] |
