# M14 gate 2a - pre-registration (sim kill-gate, written BEFORE any simulation of the new controllers)

Question: if PI+PRED gets a per-frame velocity measurement with exactly the accuracy and failure modes measured in gate 1, does tracking improve?
This is the cheap kill-gate before any firmware/rig work (gate 2b). Gate 1's literal NO-GO (GATE1_RESULT.md) stands; this is a new experiment.

## Fixed in advance
* Sim: rl/sim.py with rl/measured.json (as M10-M13), controller = rl/baselines.py PIPred with rl/pred_params.json (the shipped PI+PRED). Unchanged.
* New sensor, per exposure (rl/m14_gate2a.py): measured |image speed| and sign from an EMPIRICAL sensor built from gate-1 run `auto_run1` labelled frames (frozen_from_run1 parameters): for a true image-plane speed |v| the sensor draws one recorded frame from the nearest speed bin (0,10,20,40,60,90,130, interpolating by random choice of the two neighbouring bins, linear weights) and returns |v|_hat = |v| + (that frame's error), sign correct iff that frame's shear sign was correct. Below 10 deg/s the sign is a coin flip. `auto_run2` is used only as a sensitivity re-run of the final table, never for choices.
* True image-plane (target-relative-to-camera) velocity v_rel = d(path - pan)/dt at the exposure; pan rate from the pan history (the IMU, as in firmware). World velocity measurement = signed v_rel_hat + pan_rate. Camera blur is symmetric: ego-motion is inside v_rel by construction.
* Controllers (all identical except the velocity update after the usual alpha-beta-gamma step: v <- v + kappa * (v_meas - v)):
  A  PI+PRED, no velocity measurement (baseline)
  B1 magnitude only; sign taken from the filter's own predicted v_rel (V - pan_rate)
  B2 magnitude + shear sign (hard decision, with the measured error rate)
  O  ORACLE: true signed v_rel (no noise). This is the ceiling of ANY velocity sensor; if O does not help, nothing built on blur can.
* kappa in {0.2, 0.4, 0.6, 0.8, 1.0} chosen per controller on TRAIN seeds 100100-100139 (paths sine0.25, sine0.5, random, sum of RMS), then frozen.
* Test: seeds 200000-200199, paths sine0.25, sine0.5, random (20 s episodes, RMS after 1 s, as baselines.py), paired by seed. Also path `still` as a no-harm check. Test seeds are used exactly once, after kappa is frozen and this file is committed.
* Statistic: per path paired difference RMS(B) - RMS(A) in deg, mean with 95 % bootstrap CI over seeds (10000 resamples); Holm correction over the 3 paths x 3 variants.

## Predictions (written first)
Q1 Oracle O improves random and sine0.5 by 0.05-0.30 deg RMS (the filter's beta/gamma already extracts velocity; ceiling is small).
Q2 B1 gain is at most 40 % of the oracle gain (magnitude without sign cannot add much to a filter that already knows the sign).
Q3 B2 gain is smaller than B1 on sine0.25 (sign errors at low speed hurt) and may be negative.
Q4 No path shows a harm > 0.05 deg for the best kappa on `still`.

## Decision rule (fixed now)
* KILL gate 2b (no hardware work) unless B1 or B2 beats A on BOTH random and sine0.5 with CI above 0 AND mean gain >= 0.15 deg RMS (about 10 % of the rig's PRED RMS ~1.5 deg).
* If the oracle O fails that bar, report "no velocity sensor of this kind can help PI+PRED in this sim"; the project's honest result is then negative, and the paper-worthy statement is the measured blur physics (gate 1) plus this ceiling analysis.
* A pass here is NOT evidence about the rig: the sim has no blur-induced centroid bias and the sensor was characterised at constant speed on a still pan. Gate 2b (rig, paired, frozen firmware) is still required.
