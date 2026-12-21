# M11 secondary (descriptive)

trials: 48

| path | ctrl | n | RMS med | SD med | travel deg/s med | min valid % |
|---|---|---:|---:|---:|---:|---:|
| still6 | PRED | 6 | 0.96 | 0.22 | 0 | 100 |
| still6 | RL | 6 | 0.48 | 0.28 | 2 | 100 |
| sine12 | PRED | 6 | 2.35 | 1.49 | 29 | 100 |
| sine12 | RL | 6 | 2.63 | 1.62 | 40 | 100 |
| rand1 | PRED | 6 | 2.70 | 1.56 | 27 | 100 |
| rand1 | RL | 6 | 2.12 | 1.61 | 39 | 100 |
| rand2 | PRED | 6 | 1.82 | 1.40 | 24 | 100 |
| rand2 | RL | 6 | 2.06 | 1.53 | 37 | 100 |

| path | pair (A - B) | metric | n | median A-B | 95 % CI |
|---|---|---|---:|---:|---|
| still6 | RL - PRED | rms | 6 | -0.57 | [-1.66, +0.23] |
| still6 | RL - PRED | sd | 6 | +0.02 | [-0.08, +0.19] |
| still6 | RL - PRED | travel | 6 | +1.41 | [-0.25, +2.83] |
| sine12 | RL - PRED | rms | 6 | -0.07 | [-0.56, +1.65] |
| sine12 | RL - PRED | sd | 6 | +0.12 | [+0.03, +0.21] |
| sine12 | RL - PRED | travel | 6 | +10.54 | [+9.36, +12.83] |
| rand1 | RL - PRED | rms | 6 | -0.65 | [-2.34, +1.07] |
| rand1 | RL - PRED | sd | 6 | +0.05 | [-0.05, +0.10] |
| rand1 | RL - PRED | travel | 6 | +11.98 | [+10.01, +14.67] |
| rand2 | RL - PRED | rms | 6 | -0.04 | [-0.61, +4.24] |
| rand2 | RL - PRED | sd | 6 | +0.10 | [+0.03, +0.22] |
| rand2 | RL - PRED | travel | 6 | +12.30 | [+10.41, +14.52] |
