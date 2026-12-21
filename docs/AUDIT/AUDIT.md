# Audit of the negative ML results (M11, M11b, M12, M14, M15)

Scope: read-only. Write-ups in `Learning/`, `docs/`, code on `claude/project-thread-fkfjka` (the `pja5vk` branch is the M12 state and is strictly older, so everything there is contained in `fkfjka`). No experiment was rerun. The only thing computed is one sim diagnostic (fraction of fresh ticks, finding F1) that runs no controller. Only correctness gaps are listed. Items I checked and found sound are in the last section, so the audit is two-sided.

Chu's hypothesis was: the negatives come from bugs or wrong assumptions, not real limits. Verdict: **partly true, and not uniformly.** One sim/firmware logic mismatch (F1) and one invalid oracle (F2) are real bugs that touch several negatives. Other negatives (M12, M11 H1, M15 rig latency) are not explained by any bug I found.

## Ranked findings (most likely to have flipped a result first)

### F1. Sim PRED stops controlling when the frame is older than 200 ms; the firmware PRED does not. (HIGH)
- Sim: `rl/baselines.py:121` `if is_fresh(s) and self.have:` (copied at `rl/m15_pred.py:141`, `rl/m14_gate2a.py:96`); `rl/sim.py:248` `is_fresh` = valid and `now - capture < 0.2`.
- Firmware: `firmware/main/exercises/m9/control.c:237` `pred_active = ... mode == 2 && pp.have && pan_ok && pan_fresh`. No frame-age test. The estimate is only dropped after `PRED_LOST_US` = 500 ms (`control.c:67`, `:235`). `observation_fresh` (200 ms, `control.c:57`, `:217`) only gates the plain-PI branch.
- Why it matters in the sim: frame age is `proc` (0.095) at arrival and grows by one `period` (0.135) before the next frame, so it reaches 0.23-0.26 s every cycle. Measured on plant G, `random` path, 100 seeds, controller idle: **the sim's PRED is "fresh" on only 77 % of ticks (worst seed 55 %)**. On the other ~23 % it holds `theta_track` and the integrator. The rig PRED acts on 100 % of ticks.
- Consequences, each tied to a reported number:
  - M15 rig check 2: the sim prediction at +120 ms (4.7 deg) is the case where arrival age is 0.095 + 0.12 > 0.2, so the sim controller is never fresh. `rl/m15_latency_pred2.py` adds the delay as `proc += extra` and `capture_s` is unchanged, so the sim's information is the same as the rig's `LAT` (`control.c:204-217`). The difference is only this gate. This is a sufficient explanation for "sim overstates latency sensitivity ~3x" (the LOG attributes nothing to it). Every M15 latency number (gate 6 lat0 -0.54 / -1.36, V_all, the 4a ceiling reading "latency dominates") inherits it.
  - Sim `still` PRED 1.58 deg vs rig 0.07-0.45 (rigcheck1b, "sim still not trusted"): a controller that freezes a quarter of the ticks while a still target is tracked with deadband/hold is a candidate cause. Not isolated.
  - M11b: the policy sees `target_valid` (obs[7], same 0.2 s rule) and was trained against a base that stutters 23 % of ticks. A residual that fills those gaps earns real sim reward and zero rig reward. This is a concrete mechanism for "sim predicted RL 30-40 % better in every policy, rig 0 to -10 %" (`Learning/M11.md:162`). The audit table `docs/M11b_limits_audit.md` has 16 rows and does not list this one.
- Not isolated by any experiment. Same-seed rerun with the gate removed (or set to 0.5 s as in firmware) is a sim-only job.

### F2. The M14 gate 2a "oracle" velocity is not an oracle. (HIGH for the 0.09 ceiling, MEDIUM for the verdict)
- `rl/m14_gate2a.py:47-48`: `v_rel = dpath - pan_rate` with `pan_rate` the instantaneous one-tick difference at exposure, but `:84` uses `pr`, a different estimate (IMU-history slope over +-30 ms around `t_exp`), and `:93` applies `v_rel + pr`. The target world velocity entering the filter is therefore `dpath - pan_rate_inst + pr_smooth`, not `dpath`. During stick-slip the servo moves 3 deg per tick (150 deg/s), so `pan_rate_inst - pr_smooth` is tens of deg/s of pure error. A zero-error velocity sensor cannot be built from this code.
- Evidence the oracle is corrupted: kappa (blend weight) was chosen on train seeds at the grid minimum 0.2 for all variants including O (`rl/m14_gate2a_kappa.json`; `GATE2A_RESULT.md` "kappa was at the lowest grid value"). A noise-free velocity should be trusted fully (kappa -> 1). The write-up reads this as "time alignment of the filter"; the code shows an inconsistent rate definition.
- Also `:56` alignment: `vm` is keyed by `capture_s` but is the velocity at exposure; the filter applies it at `t_exp = capture_s - L0` (L0 = 0). Small.
- Verdict impact: the 0.087 deg "perfect velocity sensor" ceiling (and "KILL") is not a valid ceiling. A valid one would set `v := dpath(tt)` (world velocity at the exposure time) and extend the kappa grid to 1.0. I expect the true ceiling is still small (position latency dominates: M15 4a), but it was not measured. Conditional on F1: this sim also has the 23 % frozen-PRED problem, so even a corrected oracle test should be run after F1.
- Related, lower rank: the G4 fail (R2 0.89) at <= 1/2 exposure is explained in the write-up as estimator noise. A simpler candidate is the 60 Hz display: at exposure <= 17 ms the dot only moves on refresh instants, so the streak is quantised and cannot shrink proportionally (apparent T ~ 22 ms ~ one refresh). That would make G4's letter-failure an apparatus limit, not absence of signal. Not tested.

### F3. M15 gate 4b "learned predictor killed" is an out-of-family test; the deployment distribution is the family the classic filter was tuned on. (HIGH for the claim, not a code bug)
- `rl/m15_gate4b.py:11` `TRAIN_FAM = ("B", "C")` (OU walk, stop-and-go). Test families: random-4-sines, sine0.25, chirp, fast stop-go. Comparator A (`LOG.md` "Gate 4b result") was tuned in-family (random + sine0.25). The log states this ("A was tuned in-family and C/L out-of-family"). The rig trials, and every claim "this project can honestly claim", are on sines and sum-of-sines (`host/target_paths.RandomPath`).
- So the registered decision ("L fails") answers "does a predictor trained on OU/stop-go generalise to sines?", and the answer (no, Ridge on 8 differenced samples) is unsurprising. It does not answer "can a learned predictor beat a tuned classic filter on the paths the rig actually runs". The summary line "B3's realisable ML share is killed" (`docs/M15/SUMMARY.md` gates table, row 4b) overstates it.
- Model capacity also differs from the claim: L_ridge is a linear map of last 8 (dw, dt) pairs, i.e. a learned polynomial extrapolator (`rl/m15_pred.py:78-96`); L_mlp is sklearn 64-64 trained open-loop on regression RMSE and then closed on a PI that amplifies its jitter (LOG: "worse closed-loop despite better open-loop").
- Rerun: train L on the rig path generators (RandomPath, sine, still) with held-out seeds, tuned against a classic filter tuned on the same families, closed loop in the sim after F1 is fixed.

### F4. The sim plant used for M10/M11/M11b was 3-8x too hysteretic; M11/M11b/M12 policies were never retrained on the refit plant. (HIGH for M11 and M11b, none for M12)
- `rl/measured.json`: deadband 2.0, backlash 2.0 ("NOT identified ... assumed"), gain 1.26 ("ambiguous"). M15 gate 2 offline (`LOG.md`, `results/M15/gate2_replay.txt`) replays the rig REV command log through the sim plant: W_rev 3.175 deg vs rig 0.383 (M8 summary 1.012). Measured, not argued.
- `rl/runs/main` (M11) and `d1`/`e2`/`l4q` (M11b) were trained before that finding; the M11b WIDE range (`sim.py:~100`, backlash 0.5-5, gain 0.8-1.4) brackets the right value but its centre is not the rig. `measured.json` itself was never updated to the refit plant (still 2/2), so `evaluate.py` and any retrain today would reuse the wrong plant. M15 only overrides it inside its own scripts (`rl/m15_gate4a.py:16` etc.).
- Mechanism for M11: a deadband+backlash of 2+2 makes dither useful (dither linearises a deadzone). The M11 result says the RL command travels 103-135 deg/s, "135 on a still dot where PID/PRED are 0", and the sim shows the same chatter (51-116 deg/s). That is the signature of a policy exploiting the plant, not of a transfer bug. This is a hypothesis; I did not verify it by a retrain.
- Gain: sim gain fixed at 1.26 (G plant) vs the 15 deg step gain 1.003 and REV-log gain 1.168 (`LOG.md` gate 2b). The shipped feed-forward `ff 0.75` was tuned to 1.26.
- M12 does not depend on the sim, so F4 does not explain M12's null.

### F5. Undisclosed change of the sim's default noise model mid-project; the recorded-noise library is path-agnostic. (MEDIUM)
- `rl/sim.py:51` `DEFAULTS["rig_noise"] = (0.4, 1.0)`, committed in cc08438 (12-21 19:46). `measured.json` has no `rig_noise` key so every `TRAIN`/`WIDE` rig, hence every M14 gate 2a and M15 gate, draws measurement error from `rl/rig_noise.npz` (`sim.py:222-223`) instead of the M5 centroid noise. M14/M15 write-ups do not mention it (only the gate-6 override at `rl/m15_gate6.py:11`). M10/M11 sim numbers are from the old noise model, M14/M15 from the new one, so they are not comparable.
- The library (`rl/rig_noise.npz`) is 40 trials, 10 still (error sd 0.22 deg) and 30 moving (sd 0.51-0.53 deg); blocks are drawn uniformly (`sim.py:172-175`) with random sign. A still target in the sim therefore gets moving-target noise about 2x too big, and moving targets get noise that does not scale with speed. The moving-trial errors contain frame-timing misalignment x velocity, which is not frame noise. Consistent with "sim still is worse than rig".
- Source is high-passed `w - screen bearing` of PRED trials, i.e. it includes the controller's own pan/time errors (PRED smoke logs). Reasonable as a stopgap, undocumented as a limit.
- Impact: the sim's `still` rows in M15 (gate 4a still -0.54, gate 5 still -0.105) and the M11b still gate are calibrated on this.

### F6. M11 H1/H2 compared different deadbands. (MEDIUM for M11 H2 and the still-dot reading)
- `Learning/M11.md:128` (R5): "PID/RL = PI 8/120 DB 1.0, PRED = DB 0.5". H1 (RL < PRED) and H2 (PRED < PID) each cross a deadband boundary, so "predictor captured the gain" (H2) includes a DB 1.0 -> 0.5 change, and the RL still-dot RMS 2.30 vs PRED 1.09 includes it too. `Learning/M11.md:142` also notes the policy was trained with no PI deadband at all. The write-up discloses it as a caveat but states the claim anyway. H1's direction (RL not better) is unaffected because RL also dithers at the slew limit (F4).
- Base for the M11 RL was plain PI with res_max 20 deg (`rl/runs/main/config.json`), so the policy had to rebuild PRED from its features; M11b moved to PRED base with +-3 deg. Fine, but it means M11 H1 tests a harder problem than "improve PRED".

### F7. Rig-validation of the plant used a metric the same milestone calls contaminated. (MEDIUM)
- `results/M15/rigcheck1b.txt` / `LOG.md` "Rig check #1": sim PRED 1.771 / PI 1.924 vs rig PRED 1.62/1.92/1.76 "with bias". The sim has no per-boot IMU-vs-screen offset; the rig plain RMS does (rig check 2 later says the offset dominates plain RMS, trial means -3.2 .. +1.4 deg). The bias-removed rig numbers from the same log are PRED 1.03-1.05, PI 1.74-1.86 (`results/M10/night/night.log`, `rms_nb`). On those, sim PRED is ~70 % higher than the rig and the sim PRED/PI ratio is 0.92 vs the rig's 0.57. The later drift-corrected rig_lat numbers (PRED +0 ms: rand1 1.53/1.99, rand2 1.18/1.32) vs the sim prediction 1.96/1.80 are closer but still +11 % to +44 %.
- So "rig 1: sim validated at aggregate level" holds for PI and is a weak statement for PRED, which is the controller every gate builds on. Consistent with F1.
- M15 rig-2 criterion used plain RMS although the offset was known from `night.log` (`rms` vs `rms_nb`): the registered metric was a known-bad choice, so its failure by letter carries little information. The drift-corrected medians (+0.3 at +60, +1.0 at +120) are the usable result and they stand.

### F8. Training objective is L1 on true error; evaluation is RMS. (LOW-MEDIUM, M11/M11b)
- `rl/sim.py:341` `reward = -abs(err) - ...`. Pre-registered rig metric is drift-corrected RMS. The policies are trained to minimise mean |error| plus a residual penalty (res_penalty 0.15, rate_penalty 1.0 in d1), which favours leaving small errors untouched and accepting occasional large lag peaks; RMS weights exactly those peaks. A mismatch of this size would not turn +10 % into -30 %, but it removes the guarantee that sim gain implies rig-metric gain.

### F9. Drift correction takes the pointing offset of the still window as drift. (LOW-MEDIUM)
- `host/analyze_trials.py:61-78`: the line is fitted through the last second of the rehome and done still windows, which contain the controller's own parked offset (up to deadband/2: 0.25 deg for DB 0.5, 0.5 deg for DB 1.0). That offset is subtracted from the whole trial. Applied equally to all controllers in a pair, but not equal in size (F6), and `len(xs)==1` falls back to a constant offset only.
- `host/analyze_trials.py:58` `display_lag_ms=0.0`: the metric is against the Mac schedule, not what the screen shows (about 60 ms later). Same for every controller; it only matters for interpreting absolute RMS.

### F10. M11b selection and M12 label notes. (LOW; mostly disclosed)
- M11b: d1 chosen out of 4 policies smoked on the rig (`Learning/M11.md`, item 5). Winner's-curse risk; main session still came out against RL, so it could only have hidden a worse result.
- M11b f1-f3 / g0-g3 (rig-noise retrain, gated assist) exist in `rl/runs/` and were never rig-smoked; there is no `results/M11b_smoke_f*` or `_g*`. The write-up's "Next (in progress)" was superseded by M12. The statement "sim-trained residual RL fails on the rig" is established for q1/q2/d1/e2 only, i.e. for the sim before the rig-noise and DB fixes, and (F1, F4) before the freshness gate and plant were corrected.
- M12 (`rl/fit_error_model.py`): labels are `eps(t+delta)` with a per-trial line removed (`:34`), while the rig metric uses still-window drift; the training set includes the still trials, yet the closed loop gave RMS 0.97 vs 0.29 on still (+0.68). Inputs `pan_rate`, `theta_prev`, `residual_prev` are zero-masked because the logs lack them; at deployment the masked weights are zero too (`:62`), consistent. Held-out data (M11b PRED trials) was also used to pick horizon and model (disclosed). I found no leakage, sign error or time-misalignment that would hide a gain. The CI [-0.116, +0.075] around 0 on 18 pairs is tight enough that a hidden 6 % effect is unlikely.

## Per result: what survives

| result | verdict | basis |
|---|---|---|
| M11 H1 (RL not better than PRED) | **likely a real negative for that policy, but for the wrong reason**: policy trained on a 3-8x over-hysteretic plant with no PI deadband and exploited it by chatter | F4, F6; the M10 sim itself predicted ~0 on the tested paths (`Learning/M11.md:137`) |
| M11 H2 (PRED beats PID) | real effect, magnitude includes DB 0.5 vs 1.0 | F6 |
| M11b (RL worse by 10 %) | **not a clean negative**: sim base PRED froze on 23 % of ticks, sim plant/noise were off | F1, F4, F5, F10; sim-gain-without-rig-gain is exactly what F1 predicts |
| M12 (supervised residual, null) | **stands** | no leakage or sign/timing error found; null CI tight; independent of the sim |
| M14 gate 1 (blur signal real) | stands; G4 letter-fail probably an apparatus floor (60 Hz display) | F2 note |
| M14 gate 2a (velocity ceiling 0.09) | **invalid number**; direction (velocity is not the main barrier) is plausible but unmeasured | F2 |
| M15 gate 1c/3a (actuator, gain killed) | plausible; plant is the rig-fitted one, the aggregates are consistent with rig, but PRED in the sim is harsher (F1, F7) | F1, F7 |
| M15 gate 4a (target-state ceiling 0.68) | an upper bound only; inflated by F1/F7 (sim latency sensitivity ~3x too high) | F1 |
| M15 gate 4b (learned predictor killed) | **not supported as stated**: out-of-family design | F3 |
| M15 gate 5 (filter bank) | loses on registered rule; sim still rows unreliable | F5 |
| M15 rig 2 (latency raises error on the rig) | **stands**, drift-corrected medians are rig data | F7 |
| M15 gate 6 (latency dominates) | direction confirmed on the rig; magnitudes need F1 fix | F1 |

## Reruns to fix, in order of expected value per effort

1. **F1 sim fix + re-baseline** (sim only, minutes): make the sim PIPred active whenever `have` and frame age <= 0.5 s (as `control.c:237`), keep the 0.2 s gate for the plain PI only. Re-run rigcheck1b, the +60/+120 ms sim prediction, and sim `still`. If the sim then matches rig latency sensitivity and still RMS, F1 is confirmed and all of the below become meaningful.
2. **M15 gate 4a/6 and the gate 5 sim rows** on the fixed sim (the ceiling ladder). Gate 5 is already queued as rig gate 8 in the repo; the sim half is affected.
3. **M14 gate 2a oracle** with `v := dpath(tt)` and kappa up to 1.0, after step 1.
4. **M15 gate 4b** with L trained on the rig's path families and a matched in-family classic comparator, after step 1.
5. **M11b** on the fixed sim and the rig-fitted plant: retrain d1-style (PRED base, +-3 deg), include the f/g runs that were never smoked, then one rig smoke. Only if the fixed sim again predicts a gain on the moving paths. Per `CLAUDE.md`/memory, keep this to the minimum number of rig trials.
6. Optional: update `rl/measured.json` to the refit plant (deadband 0.425, backlash 0.85, gain per M15) so default tools stop using the old one; I did not change it (read-only).

## What I could not check
- Whether the d1 policy was trained before or after the sim-limit and deadband fixes (commit 5958de4, 18:53; `rl/runs/d1` has no training log). Only the 19:44 commit that added the weights is on record.
- The rig-gate-8 firmware filter bank (`3571e97`, `docs/M15/GATE1_PREREG.md` gate 8) has no result yet and was not audited beyond noting it runs the sim-tuned bank against rig.
- I did not compute the sim-vs-rig comparison again after changing the freshness gate (no reruns), so F1's size on RMS is inferred from the fresh-tick fraction, not measured.
