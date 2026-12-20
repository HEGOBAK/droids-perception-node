"""M10 T1: convert measured_m8.json (host/analyze_m8 summary) into measured.json, the layout sim.load_ranges reads.
    python3 make_measured.py [--tau 0.008 --vmax 473 --backlash 0.5 ...]   # overrides for sensitivity runs
Choices that are NOT direct measurements are in NOTES below and written into the file."""
import argparse, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(HERE, "measured_m8.json")))["measured"]
ap = argparse.ArgumentParser()
for k, v in dict(tau=m["tau_ms"] / 1e3, vmax=m["v_max_dps"], gain=1.0, deadband=1.0, backlash=1.0, dead=0.066,
                 hidden_jitter=0.020, proc=0.120, boresight=0.0).items():
    ap.add_argument("--" + k, type=float, default=v)
ap.add_argument("--out", default=os.path.join(HERE, "measured.json"))
a = ap.parse_args()
J = a.hidden_jitter
vals = dict(tau=a.tau, vmax=a.vmax, gain=a.gain, deadband=a.deadband, backlash=a.backlash, dead=a.dead,
            hidden_jitter=J, hidden=m["L0_ms"] / 1e3 - J / 2,           # firmware L0 = hidden + J/2 = 65 ms
            proc=a.proc, period=m["T_frame_ms"] / 1e3, hfov=m["theta_h_deg"], boresight=a.boresight,
            noise_e=m["sigma_w_deg"] / m["theta_h_deg"], drop=m["drop_rate"], gyro_bias=m["drift_dpm"] / 60)
NOTES = {"dead": "step test t_dead 64/68 ms", "gain": "15 deg step (1.003); 5 deg step 0.87, rev test 1.28: ambiguous",
         "backlash": "NOT identified (rev hysteresis 1.0 = deadband+backlash; poke upper bound 4.5): assumed",
         "deadband": "coordinator/M8: 1.0", "hidden_jitter": "NOT in measured_m8.json: assumed 20 ms (L0 p5..median 59..72)",
         "proc": "NOT measured in M8: FITTED so the sim PI matches the M9 rig PI (sine 6.70, random 2.40); M5 had 49-69 ms", "boresight": "0: M9 firmware subtracts the measured -1.39 (BORE), sim controllers cannot",
         "tau": "M8 flat value (5 deg step); 15 deg step gave 33 ms"}
out = {"schema": "droids-measured/1", "source": "rl/measured_m8.json via rl/make_measured.py",
       "params": {k: {"value": v, "note": NOTES.get(k, "M8")} for k, v in vals.items()},
       "extra": {"L0_recommended": m["L0_ms"] / 1e3}}      # baselines.py tune centres its L0 grid on this
json.dump(out, open(a.out, "w"), indent=1)
print({k: round(v, 4) for k, v in vals.items()})
