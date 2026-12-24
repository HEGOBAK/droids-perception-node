"""AUDIT rescoring (2026-12-24): the same paired tests as host/analyze_trials.py, under several zero-point rules, side by side.

    python3 host/rescore_audit.py results/M11 results/M11b results/M12_frozen results/M12_frozen2 [--md results/AUDIT/rescore.md]

WHY: analyze_trials.py --drift-correct (the pre-registered score) fits its zero line through the LAST SECOND of the
re-homing windows (dot at 0 deg). The audit says the camera/turntable is often still moving there. This script
measures how often (window pan peak-to-peak), then re-scores EVERY trial of EVERY controller with the same rule.

Scores (all on bearing - pan, first discard_s dropped, pilot blocks excluded, identical for every controller):
  raw    no correction
  prereg the pre-registered drift line from the still windows (analyze_trials.drift_fix) -> the numbers in the write-ups
  quiet  same line, but only from windows whose pan moves <= QUIET_PTP deg within that second (a window that is not quiet is
         skipped; no quiet window -> trial dropped from the pairs). Threshold fixed here BEFORE looking at the tests: 0.5 deg.
  nomean the trial's mean error removed (needs no still window; also removes a real constant bias, equally for all controllers)
  detr   a straight line fitted to the trial's own error removed (offset + slope; needs no still window; most conservative)
POST HOC: quiet/nomean/detr were chosen after the audit; they are a robustness check, the pre-registered score is not replaced.
"""
import argparse
import json
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import analyze_tracking as at  # noqa: E402
import analyze_trials as T  # noqa: E402

QUIET_PTP = 0.5      # deg of pan movement allowed inside the 1 s zero window
SCORES = ("raw", "prereg", "quiet", "nomean", "detr")


def windows(log):
    """The still windows drift_fix uses: [(phase, t, pan)] (last STILL_WINDOW_S of 'rehome' and 'done')."""
    t, pan, ok = log["t"], log["pan"], log["valid"] & (log["truth"] == 0)
    out = []
    for phase in ("rehome", "done"):
        sel = ok & (log["phase"] == phase)
        if not sel.any() or np.ptp(t[sel]) < 1.5 * T.STILL_WINDOW_S:
            continue
        sel &= t >= t[sel].max() - T.STILL_WINDOW_S
        out.append((phase, t[sel], pan[sel]))
    return out


def fix_quiet(log):
    w = [x for x in windows(log) if np.ptp(x[2]) <= QUIET_PTP]
    t = log["t"]
    if not w:
        return np.full_like(log["pan"], np.nan)                    # not scorable under this rule
    x, y = np.concatenate([a[1] for a in w]), np.concatenate([a[2] for a in w])
    if len(w) == 1:
        return log["pan"] - np.mean(y)
    slope, off = np.polyfit(x - x.mean(), y, 1)
    return log["pan"] - (off + slope * (t - x.mean()))


def _kept(log, skip):
    run0, run1 = log["run"]
    return (log["t"] >= run0 + skip) & (log["t"] <= run1) & log["valid"]


def make_fix(kind, skip):
    def fix(log):
        pan = log["pan"]
        if kind == "raw":
            return pan
        if kind == "prereg":
            return T.drift_fix(log)
        if kind == "quiet":
            return fix_quiet(log)
        k = _kept(log, skip)
        err = log["truth"] - pan
        if kind == "nomean":
            return pan + np.mean(err[k])
        a, b = np.polyfit(log["t"][k] - log["t"][k].mean(), err[k], 1)           # detr
        return pan + (a * (log["t"] - log["t"][k].mean()) + b)
    return fix


def score_session(session, a):
    man = json.load(open(os.path.join(session, "manifest.json")))
    p = man["protocol"]
    targs = types.SimpleNamespace(pan="pan", time_col="time_s", valid_col=None, columns=None, prefix="LOG,", pan_sign=1.0,
                                  pan_offset=0.0, skip=p.get("discard_s", 0), display_lag_ms=0.0)
    rows, ptps = [], []
    for tr in man["plan"]:
        if tr["pilot"]:
            continue
        f = os.path.join(session, tr["file"])
        if not os.path.exists(f):
            continue
        log = at.aligned_log(f, targs)
        ws = windows(log)
        ptps.append([float(np.ptp(w[2])) for w in ws])
        r = dict(tr)
        for s in SCORES:
            err = at.tracking_error(f, targs, make_fix(s, targs.skip))
            r[s] = err["rms"] if np.isfinite(err["rms"]) else np.nan
        rows.append(r)
    return man, rows, ptps


def fmt_test(t):
    return f"{t['median']:+.3f} [{t['ci'][0]:+.3f}, {t['ci'][1]:+.3f}] (n={t['n']}, p_holm {t['p_holm']:.3f})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--md")
    ap.add_argument("--boot", type=int, default=10000)
    a = ap.parse_args()
    out = ["# Rescoring under four zero-point rules (AUDIT 2026-12-24)", "",
           "Same hypotheses, same pairs, same tests as the pre-registered analysis (one-sided Wilcoxon, Holm, bootstrap CI of the median paired difference). "
           "Cells are `RMS(better) - RMS(than)` in deg: negative = the first controller is better. The `prereg` column reproduces the original write-ups.", "",
           f"`quiet` = zero line only from windows with pan peak-to-peak <= {QUIET_PTP} deg (threshold fixed before looking at tests). All of quiet / nomean / detr are post hoc.", ""]
    for s in a.sessions:
        man, rows, ptps = score_session(s, a)
        p = man["protocol"]
        flat = [x for r in ptps for x in r]
        moving = sum(x > 1.0 for x in flat)
        out += [f"## {s}  ({p.get('name', '')[:70]})", "",
                f"Zero-point windows (last 1 s of re-home / done, dot at 0): {len(flat)} windows in {len(rows)} trials; "
                f"pan moved > 1.0 deg inside the window in **{moving} ({100 * moving / max(len(flat), 1):.0f} %)**, > {QUIET_PTP} deg in "
                f"{sum(x > QUIET_PTP for x in flat)} ({100 * sum(x > QUIET_PTP for x in flat) / max(len(flat), 1):.0f} %); median window peak-to-peak {np.median(flat):.2f} deg.", "",
                "| hypothesis | " + " | ".join(SCORES) + " |", "|---" * (len(SCORES) + 1) + "|"]
        tests_by = {}
        for sc in SCORES:
            tests_by[sc] = T.run_hypothesis_tests(rows, p["hypotheses"], sc, p.get("alpha", 0.05), a.boot, 0)
        for i, h in enumerate(p["hypotheses"]):
            out.append(f"| {h['name']}: {h['better']} - {h['than']} | " + " | ".join(fmt_test(tests_by[sc][i]) for sc in SCORES) + " |")
        out += ["", "Median RMS by controller (all paths):", "", "| controller | " + " | ".join(SCORES) + " |", "|---" * (len(SCORES) + 1) + "|"]
        for c in p["controllers"]:
            out.append(f"| {c} | " + " | ".join(f"{np.nanmedian([r[sc] for r in rows if r['mode'] == c]):.3f}" for sc in SCORES) + " |")
        out.append("")
    text = "\n".join(out)
    print(text)
    if a.md:
        open(a.md, "w").write(text + "\n")


if __name__ == "__main__":
    main()
