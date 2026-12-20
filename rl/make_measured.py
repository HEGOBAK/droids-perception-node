"""M10 T1: convert measured_m8.json (host/analyze_m8 summary) into measured.json, the layout sim.load_ranges reads.
    python3 make_measured.py [--tau 0.008 --vmax 473 --backlash 0.5 ...]   # overrides for sensitivity runs
Choices that are NOT direct measurements are in NOTES below and written into the file."""
import argparse, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(HERE, "measured_m8.json")))["measured"]
ap = argparse.ArgumentParser()
for k, v in dict(tau=m["tau_ms"] / 1e3, vmax=m["v_max_dps"], gain=1.0, deadband=1.0, backlash=1.0, dead=0.046, imu_lag=0.020, disp=0.060,
                 hidden_jitter=0.010, proc=0.095, boresight=0.0).items():
    ap.add_argument("--" + k, type=float, default=v)
ap.add_argument("--out", default=os.path.join(HERE, "measured.json"))
a = ap.parse_args()
J = a.hidden_jitter
vals = dict(tau=a.tau, vmax=a.vmax, gain=a.gain, deadband=a.deadband, backlash=a.backlash, dead=a.dead, imu_lag=a.imu_lag, disp=a.disp,
            hidden_jitter=J, hidden=0.0,   # stamp - exposure ~ +5 ms (M10 T5; M8 L0 = 65 ms was vs the host screen log = camera + ~60 ms screen latency)
            proc=a.proc, period=m["T_frame_ms"] / 1e3, hfov=m["theta_h_deg"], boresight=a.boresight,
            noise_e=m["sigma_w_deg"] / m["theta_h_deg"], drop=m["drop_rate"], gyro_bias=m["drift_dpm"] / 60)
NOTES = {"dead": "servo dead time = step-test 66 ms (measured through the IMU) - imu_lag 20 ms",
         "disp": "screen/compositor latency: M8 hidden 65 ms (stamp vs host flip log) = camera ~5 + screen ~60; proc 95 ms = measured frame age at arrival; PI fit sine 6.55 / random 2.44",
         "imu_lag": "IMU pan is old: DLPF 4 (8.5 ms) + 10 ms sampling hold + integration, one 20 ms tick in the sim; rig fit L0_eff = hidden+J/2-imu_lag = -10 ms (-5..-20) matches", "gain": "15 deg step (1.003); 5 deg step 0.87, rev test 1.28: ambiguous",
         "backlash": "NOT identified (rev hysteresis 1.0 = deadband+backlash; poke upper bound 4.5): assumed",
         "deadband": "coordinator/M8: 1.0", "hidden_jitter": "assumed 10 ms",
         "proc": "frame age at arrival 94-113 ms on the rig (l0_fit.py)", "boresight": "0: M9 firmware subtracts the measured -1.39 (BORE), sim controllers cannot",
         "tau": "M8 flat value (5 deg step); 15 deg step gave 33 ms"}
out = {"schema": "droids-measured/1", "source": "rl/measured_m8.json via rl/make_measured.py",
       "params": {k: {"value": v, "note": NOTES.get(k, "M8")} for k, v in vals.items()},
       "extra": {"L0_recommended": vals["hidden"] + vals["hidden_jitter"] / 2 - vals["imu_lag"]}}   # firmware L0 in the IMU time base = stamp delay - IMU lag; baselines.py tune centres its L0 grid on this
json.dump(out, open(a.out, "w"), indent=1)
print({k: round(v, 4) for k, v in vals.items()})
