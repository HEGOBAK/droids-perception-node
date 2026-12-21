# M11b: firmware limits vs. simulator (audit 2026-12-21, after the placement-1 LIMP)

Sources: `firmware/main/exercises/m11/control.c` (FW), `rl/sim.py`, `rl/baselines.py`, `rl/runs/<policy>/config.json`.

| # | Limit / cutoff | Firmware | Simulator | Verdict |
|---|---|---|---|---|
| 1 | Command clamp | `LIMIT_DEG` 20 (control.c:53) | `LIMIT` 20 (was 45: hid the 22 deg LIMP) | match (fixed today) |
| 2 | Slew | `MAX_STEP_DEG` 3 per 20 ms tick = 150 deg/s | `MAX_STEP` 3.0 | match |
| 3 | Servo gain | 12.5 us/deg, pulse 1403..1903 us at +-20 deg, inside the 1050..1950 clamp (never binds) | gain fitted 1.26, TRAIN 0.88-1.64, WIDE 0.8-1.4 | match; 20 deg command can give about 25 deg pan, so peak margin is checked, not assumed |
| 4 | LIMP hard cutoff | `LIMP_PAN_DEG` 22 on measured pan | none | does not match: replaced by a pre-flight rule, peak pan <= 20 deg (margin >= 2) on every path and corner |
| 5 | Stall latch | command >= 19.5 and pan rate < 3 deg/s for 50 ticks -> command 0 | none | does not match: covered by the same margin rule (command never near 20) |
| 6 | Jitter cutoff | command travel > 149 deg per 1 s window, 4 windows | none | does not match: 1 s travel observed on the rig 25 deg/s mean, max 67 (PRED smoke); cutoff not near |
| 7 | Error deadband (PRED path) | `DB 0.5` deg with 1.5x hysteresis, freezes command and integrator | PI/PIPred base has no error deadband (servo deadband only) | does not match: unmodelled; both PRED and RL run with it on the rig, so the comparison is fair; sim RMS is a few % optimistic; verified by the rig smoke |
| 8 | PRED parameters | kp 3.5, ki 10, ff 0.75, bl 2, lead 0.025, a/b/g 0.7/0.7/0.1, `PRED_DT` 0.02 | `rl/pred_params.json` via `load_pred` (same file) | match |
| 9 | Residual: bound, rate limit, still gate, history | `RL_RATE_MAX_DEG` 0.5, `RL_STILL_GATE` 1.0, `RL_HIST` 4 (static assert on 27 inputs), res max 3 from the policy header | config.json: rate_max 0.5, still_gate 1.0, hist 4, res_max 3 | match |
| 10 | Order of residual shaping | gate, guard, rate limit, add, clamp | gate, guard, rate limit, add, `limit()` | match |
| 11 | Outward guard (new) | fade to 0 between |pan| 17 and 19 when residual and pan have the same sign | `guard=True`, same formula on pan_meas | match (port tested on the rig smoke) |
| 12 | Residual fade-out on leaving RL (new) | fades at 0.5 deg/tick | sim never leaves RL | not modelled: rig check (kick <= 5 deg) |
| 13 | Observation inputs | obs[5] = Ip when PRED is active, else I; 27 inputs | same | match (checked on the rig with `check_obs` earlier, 8.9e-07 deg) |
| 14 | Start-of-trial kick | RL -> PID/PRED switch kicked pan to 21 deg in M11a (old +-20 residual vanishing at once) | not modelled | fixed at source (row 12); rig check |
| 15 | Travel | rig PRED 1 s travel mean ~25 deg/s | sim PRED 17-21 deg/s | does not match (sim 20-45% low): travel limit judged as a rig ratio RL/PRED <= 1.5 |
| 16 | Still-dot RMS floor | rig PRED still RMS 0.3 (drift-corrected) | 0.09 | does not match (no sensing/quantisation floor): still non-inferiority is judged on the rig |
