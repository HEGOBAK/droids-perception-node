# M15 summary: what limits a cheap pan tracker, tested gate by gate

Branch `claude/project-thread-fkfjka`. Full trace with every prediction, pre-registration commit, raw output path and decision: `docs/M15/LOG.md`; rules and amendments: `docs/M15/GATE1_PREREG.md`. All numbers are paired RMS tracking error in degrees on the rig-fitted plant unless noted; CIs are 95 % bootstrap over 200 fresh seeds.

## Gates (every one pre-registered and committed before its test run)
| gate | question | result | decision |
|---|---|---|---|
| M14 2a | does a perfect velocity sensor help PI+PRED? | 0.09 | killed |
| 1, 1b | does a perfect actuator help? (assumed 2/2 plant) | 0.25 vs retuned baseline | proceed (provisional) |
| 2 offline | does the IMU resolve the hysteresis; is the sim plant faithful? | IMU yes (0.01 deg steps); sim plant had 3-8x the rig's reversal hysteresis | refit plant |
| 1c | perfect actuator on the rig-fitted plant | feedback-reachable ceiling 0.11 (bar 0.15); removing all backlash 0.00 | **actuator compensation killed** |
| 3a | is the static gain (1.26) a real loss? | 0.06 with fixed gain and fine grid (0.37 earlier was a tuning-grid artefact) | killed |
| 4a | oracle target state (true w, v, a) | **0.68 (1.29 -> 0.61)** | target information is the barrier |
| 4b | learned / out-of-family predictor vs classic | worse than the in-family tuned filter by 0.8-2.2 deg; no gain over a retuned classic | **killed** (honest negative) |
| 5 | one fixed controller for six motion families (filter bank) | wins chirp by 1.48 but loses 0.37 on sines; fails 3 of 3 registered conditions | killed |
| 6 | what is inside the 4a gap? | latency >> noise (random -0.54 vs -0.23; stop-go -1.36 vs -0.11); fps variant uninterpretable (filter not designed for 50 fps) | informational |
| rig 1 | does the fitted plant match the rig? | PI 1.92 vs rig 1.88-1.98; PRED 1.77 vs 1.62-1.92 (on the rig's own path) | sim validated at aggregate level |
| rig 2 | does added latency hurt as the sim predicts? | +0.3 deg at +60 ms, +1.0 at +120 ms; sim said +0.83 / +2.8 | direction confirmed; registered criterion failed by letter; sim ~3x too sensitive |

## Claims we can defend
1. A measured ceiling ladder for this rig: velocity sensing 0.09, actuator (feedback-reachable) 0.11, static gain 0.06, target state 0.68. The bottleneck is information about where the target is, which camera latency limits; it is not the servo.
2. Camera latency causally degrades tracking on the real rig: +60 ms costs ~0.3 deg and +120 ms ~1.0 deg (12 trials, no LIMP, drift-corrected RMS; a convex curve).
3. The old simulator plant over-stated the servo's hysteresis (3.2 vs 0.4-1.0 deg); the refit plant reproduces rig PI and PRED RMS within ~5 % on the rig's own random path.
4. Five plausible ML/engineering barriers were each killed by a rule written down in advance, including two I nearly reported as wins (a 0.37 gain artefact and a plant artefact).

## Non-claims / known flaws (disclosed)
* No ML method beat a classic baseline in M15. The learned predictor was trained on different motion families than it was tested on, by design; in-family it might do better but that would exploit the path generator.
* Rig 2's registered criterion failed by letter (plain RMS is dominated by the per-boot IMU offset; the drift-corrected metric was not registered). The sim overstates latency sensitivity ~3x, so gate 6's magnitudes are upper bounds.
* Gates 1-6 are sim results; rig 1 validates only aggregate RMS, not the still-dot behaviour (sim still is worse than rig).
* Gate 6's 50 fps variant is invalid (filter gains are per frame). Gate 4b's classic Pareto front was built from a poor filter and was not used for a claim.
* Mistakes found and fixed: the `dead` override bug (gate 1), accidental overwrite of rl/measured.json by host/analyze_sysid.py (restored from git).

## Next (not started): M16, end-to-end latency
Measure the latency budget on the rig (exposure, readout/JPEG, detection, control, servo dead time; ~60 ms of the measured lag is the Mac display, not the rig, and cutting it must never count as a win). Candidates, each with a pre-registered gate against the classic version: ROI or lower-resolution capture for higher fps, detection on partial frames (rolling shutter), a learned latency compensator using the IMU. First recalibrate the sim's latency sensitivity against the rig_lat curve.

## Reproduce
`rl/m15_gate1.py|1b|1c|3a|4a|5|6.py` (`train` then `test`), `rl/m15_gate2_replay.py`, `rl/m15_rigcheck1b.py`, rig: `results/M15/run_rig_lat.sh` with firmware `build_m15` (`-DM9_BUILD=1`, `LAT <ms>` command). Sim venv: python3.12 + numpy + gymnasium + scikit-learn.
