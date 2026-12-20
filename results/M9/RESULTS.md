# M9 results (in progress)

Rig: D = 250 mm, board on the M9 build (`idf.py -B build_m9 -DM9_BUILD=1`), `host/m9_report.py` for metrics. Error = bearing - pan.

## Firmware (`firmware/main/exercises/m9/`)
- `control.c` = M8 control + the M7 re-tune (PAN_SIGN -1, zero after 1.5 s centring, STABILIZE off, PI 15/120). The M8 copy still had PI 10/10 and STABILIZE on.
- Boresight: `e_ref = tan(b)/tan(HFOV)`, PI uses `e - e_ref`; `b` = -1.39 deg (M8) by default, `BORE <deg>` at run time.
- `pipred.c/.h` (pure C, host-tested): 64-entry pan history, `w = pan_at(capture - L0) - atan(e tan HFOV) + b`, alpha-beta-gamma, predict, RL features.
- `MODE PRED`: PI on `e_p = -(w_pred - pan)/HFOV` with its own gains, + FF + backlash inverse, bumpless in/out, falls back to the PI when no estimate.
- `PRED,t,pan,pan_at(now-200ms),w,v,w_pred,e_p,reason,red_px,blobs` text row every 10 ticks (debug; silence before M11).
- Constants: `rl/pred_params.json` -> `m9/pipred_params.h` (L0 = 0.065 s from M8, HFOV 22.28). Not tuned on the rig.

## 1. Bias correction (step 0)
| run | BORE | mean(bearing - pan) | RMS |
|---|---|---|---|
| M7 re-tune sine/random (no correction) | - | -1.8 .. -2.3 | 3.5 - 5.3 |
| still 0 deg, PID, 30 s (`still-PID-bias0-b139-*`) | -1.39 | **-0.33** | 1.30 (hunting around the deadband) |

One bearing only. Not yet confirmed at +-10 (see the blocker).

## 2. Blocker: target visibility (19:17 - 19:30 local)
Camera held at 0 (`TEST HOLD 0`), dot on a 0.1 Hz sine of +-20 deg (`sine-nomode-vis-sweep-*`): share of valid frames per true bearing:

| bearing | -20..-15 | -15..-10 | -10..-5 | -5..0 | 0..5 | 5..10 | 10..15 | 15..20 |
|---|---|---|---|---|---|---|---|---|
| valid | 4 % | 62 % | 95 % | 72 % | 45 % | 26 % | 0 % | 0 % |

Earlier today (M8 scale test, M7 re-tune random run) the same sweep was 100 % valid. At a still +10 deg the first frame was valid (207 red px), the PI swung to 12.8 deg, then `too small (noise)` with 1-14 red pixels for the whole run (`still-PID-p2-b10-*`, `still-PID-dbg-b10-*`). `still-PID-p2-b-10-*` ends at the +-20 limit with the dot lost. Hold runs at 0/6/12/18 deg with the dot at +10 (`still-nomode-hold*`): valid 9 / 0 / 0 / 12 %.
Not touched: screen, lid, brightness (display reads 168 nits, 50 %). Vision thresholds are identical to M7 (`diff m4/vision.c m8/vision.c` only changes timestamps). Suspect: lighting / auto-exposure or a shifted rig. Needs a physical check; P1-P5 wait for it.
