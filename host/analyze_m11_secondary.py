"""M11 secondary numbers (docs/protocol.json "secondary_not_hypotheses"): descriptive, no p-values.

    python3 host/analyze_m11_secondary.py results/M11 [--drift-correct]

Per trial: RMS (as analyze_trials), bias-removed RMS (SD of the error), command travel
(mean |d theta_cmd| per second over the run, from the SAMPLE frames), LIMP flag.
Per path and pair of controllers: median paired difference over blocks with a bootstrap 95 % CI.
Writes <session>/secondary.md.
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_trials as an  # noqa: E402
import analyze_tracking as at  # noqa: E402


def travel_of(path, discard_s):
    t, th = [], []
    run0 = None
    with open(path, newline="") as f:
        for r in csv.reader(l for l in f if not l.startswith("#")):
            if len(r) < 7:
                continue
            if r[2] == "run" and run0 is None and r[1] not in ("nan", "trial_t"):
                run0 = float(r[0]) - float(r[1])
            if r[3] == "serial" and r[6].startswith('{"kind": "sample"'):
                d = json.loads(r[6])
                t.append(d["time_s"]); th.append(d["theta_cmd"])
    t, th = np.array(t), np.array(th)
    if len(t) < 100:
        return float("nan")
    i = np.arange(len(t))                                  # 50 Hz ticks since the log started: rehome 2 s + countdown 1 s, then the run
    keep = (i >= int((3.0 + discard_s) * 50)) & (i < int(33.0 * 50))
    d = np.abs(np.diff(th[keep]))
    return float(d.sum() / (len(d) * 0.02))


def ci(d, seed=0, n=10000):
    rng = np.random.default_rng(seed)
    d = np.asarray(d)
    m = [np.median(rng.choice(d, len(d))) for _ in range(n)]
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("session")
    p.add_argument("--drift-correct", action="store_true")
    a = p.parse_args(argv)
    man = json.load(open(os.path.join(a.session, "manifest.json")))
    proto = man["protocol"]
    targs = an.tracking_args(argparse.Namespace(pan="pan", time_col="time_s", valid_col=None, columns=None, pan_sign=1.0), proto["discard_s"])
    rows = []
    for t in man["plan"]:
        if t["pilot"]:
            continue
        path = os.path.join(a.session, t["file"])
        if not os.path.exists(path):
            continue
        r = at.tracking_error(path, targs, an.drift_fix if a.drift_correct else None)
        e = r["err"][r["valid"]]
        rows.append(dict(t, rms=r["rms"], sd=float(np.std(e)), travel=travel_of(path, proto["discard_s"]), valid=r["valid_pct"]))
    out = ["# M11 secondary (descriptive)", "", f"trials: {len(rows)}", ""]
    by = {}
    for r in rows:
        by.setdefault((r["path"], r["mode"]), {})[r["block"]] = r
    out.append("| path | ctrl | n | RMS med | SD med | travel deg/s med | min valid % |")
    out.append("|---|---|---:|---:|---:|---:|---:|")
    for pth in [q["name"] for q in proto["paths"]]:
        for c in proto["controllers"]:
            v = list(by.get((pth, c), {}).values())
            if v:
                out.append(f"| {pth} | {c} | {len(v)} | {np.median([x['rms'] for x in v]):.2f} | {np.median([x['sd'] for x in v]):.2f} | "
                           f"{np.median([x['travel'] for x in v]):.0f} | {min(x['valid'] for x in v):.0f} |")
    out += ["", "| path | pair (A - B) | metric | n | median A-B | 95 % CI |", "|---|---|---|---:|---:|---|"]
    for pth in [q["name"] for q in proto["paths"]]:
        for A, B in [("RL", "PRED"), ("PRED", "PID"), ("RL", "PID")]:
            ba, bb = by.get((pth, A), {}), by.get((pth, B), {})
            blocks = sorted(set(ba) & set(bb))
            for m in ["rms", "sd", "travel"]:
                d = [ba[b][m] - bb[b][m] for b in blocks]
                if len(d) >= 3:
                    lo, hi = ci(d)
                    out.append(f"| {pth} | {A} - {B} | {m} | {len(d)} | {np.median(d):+.2f} | [{lo:+.2f}, {hi:+.2f}] |")
    text = "\n".join(out)
    open(os.path.join(a.session, "secondary.md"), "w").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
