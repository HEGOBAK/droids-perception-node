#!/usr/bin/env python3
"""Check M11 on the board against numpy: recompute every logged residual from the logged inputs.

The firmware sends one OBS frame per RL tick when OBS logging is on ("OBS ON", or
LOG_OBS_DEFAULT true in m11/control.h): the exact float32 inputs the policy saw and the residual
it returned (see host/telemetry.py). This tool feeds the same inputs to the numpy forward pass of
the .npz the header was exported from and reports the largest difference.

Input: the target_screen CSV of an M11 run, results/M11-dev/<log>.csv. OBS frames are found as
JSON objects in its "line" column (or anywhere on a line of a text log, "OBS,{json}"); a raw byte
capture (.bin) also works. Each OBS item must be a dict with these keys:
    kind      "obs"
    seq       u16 tick counter (same as the SAMPLE of that tick)
    t_us      u32 µs
    time_s    float s (telemetry.Parser unwraps t_us across 2^32)
    obs       list of N floats (the float32 inputs the policy saw)
    residual  float deg (the policy output)
    ok        bool: the policy ran and its output was finite (residual compared only then)
    applied   bool: the residual reached the servo (optional, defaults to true)

    python3 host/check_obs.py results/M11-dev/<log>.csv rl/runs/example/policy.npz
    python3 host/check_obs.py results/M11-dev/<log>.csv rl/runs/example/policy.npz --tol 1e-3 --csv residuals.csv
Exit code 0 = PASS, 1 = FAIL (difference above --tol, wrong input count, or no frame with ok = 1
so nothing was compared), 2 = no OBS frames at all.
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_policy as ep          # noqa: E402  (same forward pass the exporter used for the self-test)
import telemetry                    # noqa: E402

# Physical sanity ranges per input (index → (low, high)); values outside are reported, not failed.
RANGES = {2: (0.0, 0.5), 7: (0.0, 1.0), 10: (0.0, 0.5)}


def read_obs(path):
    items = []
    if path.endswith(".bin"):
        parser = telemetry.Parser(pass_text=False)
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                items += [x for x in parser.feed(chunk) if isinstance(x, dict) and x.get("kind") == "obs"]
        return items, parser.stats
    lines = []
    with open(path, newline="") as f:
        if path.endswith(".csv"):
            rows = [r for r in f if not r.startswith("#")]
            lines = [r.get("line", "") for r in csv.DictReader(rows)]
        else:
            lines = f.read().splitlines()
    for line in lines:
        start = line.find("{")
        if start < 0 or '"obs"' not in line:
            continue
        try:
            item = json.loads(line[start:line.rfind("}") + 1])
        except json.JSONDecodeError:
            continue
        if item.get("kind") == "obs":
            items.append(item)
    return items, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", help="target_screen CSV (results/M11-dev/<log>.csv), a text log, or a .bin raw capture")
    ap.add_argument("npz", help="the policy .npz the firmware header was exported from")
    ap.add_argument("--tol", type=float, default=1e-3, help="PASS if max |device − numpy| below this (deg)")
    ap.add_argument("--csv", help="write seq,time_s,device_residual,numpy_residual,diff,ok per frame")
    args = ap.parse_args(argv)

    p = ep.load(args.npz, require_pred=False)
    n = p["W1"].shape[1]
    items, stats = read_obs(args.log)
    print(f"check_obs: {os.path.basename(args.log)}  policy {os.path.basename(os.path.dirname(os.path.abspath(args.npz)))}/{os.path.basename(args.npz)} "
          f"({n} inputs, base {p['base']}, res_max {p['res_max']:g} deg)")
    if not items:
        print("no OBS frames found (send \"OBS ON\" while in MODE RL)")
        return 2

    bad_n = [x for x in items if len(x["obs"]) != n]
    if bad_n:
        print(f"RESULT FAIL: {len(bad_n)} frames carry {len(bad_n[0]['obs'])} inputs, the npz expects {n} "
              "(wrong policy_weights.h on the board?)")
        return 1

    rows, worst, worst_item = [], 0.0, None
    for x in items:
        want = ep.forward(p, x["obs"])
        got = x["residual"] if x["ok"] else 0.0
        diff = abs(got - want) if x["ok"] else float("nan")
        rows.append((x["seq"], x["time_s"], got, want, diff, int(x["ok"])))
        if x["ok"] and diff > worst:
            worst, worst_item = diff, x
    ok = [r for r in rows if r[5]]
    diffs = np.array([r[4] for r in ok]) if ok else np.zeros(1)
    seqs = [x["seq"] for x in items]
    gaps = sum(((b - a - 1) & 0xFFFF) for a, b in zip(seqs, seqs[1:]) if 0 < ((b - a) & 0xFFFF) < 1000)
    print(f"obs frames: {len(items)}  (policy ok {len(ok)}, rejected {len(items) - len(ok)}, "
          f"applied {sum(x.get('applied', True) for x in items)})  missing ticks: {gaps}"
          + (f"  crc errors: {stats['crc_errors']}" if stats else ""))
    at = f" at seq {worst_item['seq']} (t {worst_item['time_s']:.2f} s)" if worst_item else ""
    print(f"residual max |device - numpy| = {worst:.2e} deg{at}   mean {float(np.mean(diffs)):.2e} deg")
    res = np.array([r[2] for r in ok]) if ok else np.zeros(1)
    print(f"residual range {res.min():+.3f} … {res.max():+.3f} deg, at the ±{p['res_max']:g} limit "
          f"{int(np.sum(np.abs(res) >= p['res_max'] - 1e-6))} times")
    for i, (lo, hi) in RANGES.items():
        if i < n:
            vals = np.array([x["obs"][i] for x in items])
            out = int(np.sum((vals < lo - 1e-6) | (vals > hi + 1e-6)))
            print(f"input {ep.OBS_NAMES[i]}: {vals.min():.3f} … {vals.max():.3f}" + (f"  OUT OF RANGE x{out}" if out else ""))
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["seq", "time_s", "device_residual", "numpy_residual", "diff", "ok"])
            w.writerows(rows)
    if not ok:                                   # nothing compared: not a pass
        print(f"RESULT FAIL: none of the {len(items)} OBS frames has ok = 1 (policy never ran / every "
              "output rejected), nothing was checked")
        return 1
    passed = worst < args.tol
    print(f"RESULT {'PASS' if passed else 'FAIL'} (tol {args.tol:g} deg, {len(ok)} frames checked)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
