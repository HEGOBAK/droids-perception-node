# M13 plan - self-calibrating PI+PRED (written 2026-12-21, before any M13 data)

## 0. Claim and the objection to it
**Claim:** a small net on the ESP32 reads a ~20 s wiggle at a new placement, estimates the rig parameters (L0, servo gain, half-FOV, boresight/horn offset, backlash), and sets the PI+PRED constants, so PRED stays tuned without a human running M8.

**Objection (must be settled first):** a placement change (laptop moved / tilted, D changed) mostly does **not** change the parameters M8 measures. L0 (camera + pipeline), servo gain, backlash and half-FOV belong to the rig; the screen latency is the same panel. What moves with a placement is D, lean, pitch/lateral of the dot, dot size in pixels (centroid noise/bias) and target angular speed. If M8 re-measured at a new placement gives the same numbers, there is nothing to calibrate and "hand-calibrated ceiling" == "fixed-tuned". M8's own run-to-run spread is already L0 +-5-8 ms, half-FOV 22.1-22.4, boresight +-0.5 deg, rev gain 0.87-1.28. A net cannot be more accurate than that ground truth.

So the plan is staged with kill gates. Each gate reports before anything is built.

## 1. Stages and gates
| Stage | What | Cost | Gate (written now) |
|---|---|---|---|
| **S0 decisive** | Chu moves the laptop (placement 2, section 5). Re-run M8 tools at P2 with existing `build_m8`; compare to P1 numbers. | ~15 min rig, no new firmware | If every parameter is within M8's own spread -> **stop, report "placements do not move the parameters"**. No net. |
| **S1 headroom** | Only if S0 shows a shift. Sim sensitivity (`rl/sim.py`): closed-loop RMS vs error in each parameter (L0 +-30 ms, gain +-25 %, FOV +-2 deg, bore +-1.5 deg). Then rig: paired PRED-fixed vs PRED-hand at P2 (needs the `PP` setter, section 3). | sim 5 min; rig ~15 min | If median(fixed - hand) < 0.10 deg (the M12 margin) **or** < 10 % of PRED RMS -> stop, report the gap. A net cannot win more than the gap. |
| **S2 build** | Only if S1 gap is real. Dataset, estimator net, plain least-squares baseline, offline test. | sim/offline | Net must beat the LS fit (the `analyze_m8` style) on held-out **rig** wiggles, otherwise the net adds nothing. |
| **S3 rig session** | Pre-registered: SELF vs FIXED vs HAND at 2-3 placements. | ~45 min | section 4 |

## 2. Perturbations that really change parameters (if S0 says placements do not)
Moving the laptop may be too weak. Reversible, no tape or glue:
- **Injected shifts in firmware** (extra delay on frame use = L0 +30/+60 ms; command scale 0.8 = servo gain; HFOV mis-set = camera). Truth is **known by construction**, no M8 noise in the label. Must be reported as *emulated* parameter shifts, not new hardware.
- Real ones where available: camera frame-rate/exposure setting (changes L0 and period), a load on the servo arm via a printed clip (backlash/gain), USB vs battery supply.
Honest limit: we have one rig. "Generalises to another rig" cannot be claimed from this, only "recovers shifts of one rig".

## 3. Reuse (nothing rewritten)
- **M8:** `host/m8_record.py`, `host/m8_sync.py`, `host/analyze_m8.py` (ground truth for L0, FOV, boresight, gains, W_rev), `firmware/main/exercises/m8` TEST commands. `rl/measured_m8.json` = P1 truth.
- **M9:** `m9/pipred.c`, `rl/pred_params.json` (kp 3.5, ki 10, L0 0, alpha/beta .7, gamma .1, lead .025, ff .75, bl 2). **Gap:** these are compile-time (`pipred_params.h`); M13 firmware needs one new command `PP <name> <value>` (small, in `m11/commands.c` style) so FIXED/HAND/SELF differ only by runtime constants and share one binary.
- **M10:** `rl/sim.py`, `rl/make_measured.py` (sim refit from a measured.json), `rl/baselines.py`, `rl/calibrate_m10.py`. Sim variations = randomised measured.json around P1.
- **M11/M12:** `host/run_trials.py` + `host/analyze_trials.py` (paired protocol, Holm, visibility guard), `rl/export_policy.py` + C forward pass/pytest (`m11/policy.c`), `rl/fit_error_model.py` (train on real rig logs), `host/replay_rig_inputs.py`, `host/rig_guide.py` (placement geometry), `docs/protocol_m12_frozen2.json` as the template.
- Data: all PRED/PID logs in `results/M8, M10, M11*, M12*` (one placement, D = 250 mm).

## 4. Pre-registered protocol (S3, frozen before data; only if S1 passes)
- Controllers: **FIXED** (P1 constants, never touched), **SELF** (net estimate -> `PP`, one 20 s wiggle at the start of each block, same wiggle for all), **LS** (non-ML baseline: plain least-squares system-ID fit from the *same* wiggle, same `PP` mapping; the net must beat it), **HAND** (constants refit from the M8 numbers measured at that placement: ceiling).
- Placements: P1 (D 250) plus P2, P3 chosen by Chu (D +-60 mm and/or lid lean +-8 deg), nothing re-tuned. Each at least 4 blocks x 3 moving paths (sine12, rand1, rand2) + still6 as a guard.
- Metric: per-trial RMS, drift-corrected, last 27 s of 30 s (as M12). Pairs by (block, path).
- H1 SELF better than FIXED; H1b **SELF better than LS** (the claim that the network is needed; if not supported, the result is reported as "self-calibration works, the net is not why"); H2 SELF no worse than HAND by > 0.10 deg. One-sided Wilcoxon, Holm over 3 hypotheses x placements x paths, alpha 0.05, bootstrap CI of the median. Still6: SELF - FIXED <= +0.10 (M12 lesson: a learned part must be quiet on a still dot).
- Success = H1 supported at >= 2 placements **and** SELF closes >= 50 % of the FIXED-HAND gap. Anything else is reported as a null, with the gap.
- Safety/rig rules: rig is the judge; rig smoke (1 block) with written predictions before any full run; tested watcher; dot-coverage guard (invalid trials set aside); LIMP margin >= 2 deg (peak <= 17.4 deg as M12); no tape or glue; servo parked limp (`build_m11_off`) at the end.

## 5. Risks
1. **No headroom** (most likely, see section 0). Cheapest to find out, hence S0 first.
2. **Label noise** = M8 spread (L0 +-8 ms). Net cannot beat it; sensitivity check in S1 says if it matters.
3. **Sim-to-real** killed M11a/b. Mitigation: train on real wiggles; sim variations only augment; gate by held-out real data.
4. **One rig, one operator**: few distinct parameter points -> a net can memorise. Mitigation: LS baseline and leave-one-placement-out.
5. **Net is an overcomplication**: if LS system-ID does as well, the honest result is "self-calibration works (by LS)", still a valid result, but not an NN result.
6. **Flash RAM/time on ESP32** for a wiggle estimator: tiny net, fine; must not touch the 50 Hz loop.
7. 7 fps camera: a 20 s wiggle gives only ~140 frames; the identifiability of L0 and gain from that is itself unproven.

## 6. Decisive first physical step
See thread message: Chu moves the laptop to P2, measures D, then S0 (M8 re-measure) runs. Pass/fail is section 1, S0.
