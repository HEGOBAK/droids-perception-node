"""AUDIT rescoring of M10, M11 (PRED vs PI) and rig gates 9-11 (shipped PRED A, retuned classic S, learned MLP L), 2026-12-24.

    python3 host/rescore_gates.py score  --out results/AUDIT/rescore_gates_trials.json   # per-trial scores from the raw logs
    python3 host/rescore_gates.py report --trials results/AUDIT/rescore_gates_trials.json --md results/AUDIT/rescore_gates.md

POST HOC. The pre-registered scores are kept and shown next to every new one; nothing here replaces a verdict.
Every controller gets the same rule for every score, and the score list below was fixed before any claim was tested.

Scores (deg, per trial, same rows as the pre-registered score: first discard_s dropped, valid rows only):
  prereg      the published score. Gates / M11: pan minus the line fitted through the last 1 s of the re-home and done
              windows (analyze_trials.drift_fix). M10 has no re-home window (ZERO at start, "RMS with bias removed"), so
              its published score is the trial-mean-removed RMS, i.e. identical to `nomean`.
  nomean      trial mean error removed (needs no still window)
  detr        a straight line fitted to the trial's own error removed (offset + slope)
  prereg_l50  prereg, but the truth is the dot 50 ms later (display lag, the fitted screen delay; sensitivity, not a new rule)
  cam_sd      camera only, no IMU: SD of the dot's angle in the image (atan(e*tan(HFOV/2)), HFOV 22.28) over NEW frames
              (a frame is new when frame_age_ms drops) in the scored window; a constant camera/screen offset drops out
  cam_rms     same, but not centred (a constant boresight offset stays in; common to all arms of one rig session)
nomean/detr/cam_sd remove a real constant bias too, so they cannot judge a still dot; cam_rms is the still-dot score.
Camera-only caveats: camera error is the pointing error at capture time (about frame_age ago), a predictor that aims
ahead is judged at that older moment, the screen's own delay and the 7 fps sampling stay in, and the score is blind to
what the turntable does between frames.
"""
import argparse
import csv
import glob
import json
import math
import os
import re
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import analyze_tracking as at  # noqa: E402
import analyze_trials as T  # noqa: E402
import rescore_audit as RA  # noqa: E402

HFOV = 22.28
LAG_MS = 50.0
SCORES = ("prereg", "nomean", "detr", "prereg_l50", "cam_sd", "cam_rms")
ARM = {0: "A", 3: "S", 4: "L"}


# ----------------------------------------------------------------------------- per-trial scoring
def _targs(skip, lag_ms=0.0):
    return types.SimpleNamespace(pan="pan", time_col="time_s", valid_col=None, columns=None, prefix="LOG,", pan_sign=1.0,
                                 pan_offset=0.0, skip=skip, display_lag_ms=lag_ms)


def _rms(log, fix, skip):
    run0, run1 = log["run"]
    keep = (log["t"] >= run0 + skip) & (log["t"] <= run1)
    err = (log["truth"] - fix(log))[keep]
    e = err[log["valid"][keep]]
    return float(np.sqrt(np.mean(e ** 2))) if len(e) else math.nan


def camera(path, skip):
    """Camera-only error on NEW frames of the scored window: (sd, rms, n) in deg."""
    _, rows = at.read_log(path)
    prev, es = None, []
    for r in rows:
        if r["kind"] != "serial" or not r["line"].startswith("{"):
            continue
        try:
            j = json.loads(r["line"])
        except ValueError:
            continue
        if j.get("kind") != "sample":
            continue
        age = j["frame_age_ms"]
        new = prev is None or age < prev
        prev = age
        if new and r["phase"] == "run" and j["target_valid"] and float(r["trial_t"]) >= skip:
            es.append(math.degrees(math.atan(j["e"] * math.tan(math.radians(HFOV)))))
    es = np.array(es)
    if len(es) < 10:
        return math.nan, math.nan, len(es)
    return float(es.std()), float(np.sqrt(np.mean(es ** 2))), len(es)


def score_file(path, skip, window_zero=True):
    log = at.aligned_log(path, _targs(skip))
    log50 = at.aligned_log(path, _targs(skip, LAG_MS))
    out = {}
    nom, det = RA.make_fix("nomean", skip), RA.make_fix("detr", skip)
    out["raw"] = _rms(log, lambda l: l["pan"], skip)
    out["nomean"] = _rms(log, nom, skip)
    out["detr"] = _rms(log, det, skip)
    if window_zero:
        out["prereg"] = _rms(log, T.drift_fix, skip)
        out["prereg_l50"] = _rms(log50, T.drift_fix, skip)
        ws = RA.windows(log)
        out["win_ptp"] = [float(np.ptp(w[2])) for w in ws]
        pre = T.drift_fix(log)
        out["zero_shift"] = float(np.mean(pre - log["pan"]))        # what the zero rule subtracted (deg)
    else:
        out["prereg"], out["prereg_l50"] = out["nomean"], _rms(log50, nom, skip)
        out["win_ptp"], out["zero_shift"] = [], float("nan")
    out["cam_sd"], out["cam_rms"], out["n_cam"] = camera(path, skip)
    return out


# ----------------------------------------------------------------------------- collect
def collect_gates(rows):
    sys.path.insert(0, os.path.join(ROOT, "results", "AUDIT"))
    import rig_g9_analyze as g9
    for gate in ("g9", "g10", "g11"):
        os.environ["G9_DIR"] = os.path.join(ROOT, "results", "AUDIT", f"rig_{gate}")
        for t in g9.load():                                          # same trial set and published rms as the gate analysis
            s = score_file(t["file"], 3.0)
            assert abs(s["prereg"] - t["rms"]) < 1e-6, (t["file"], s["prereg"], t["rms"])
            rows.append(dict(s, group=gate, block=f"b{t['block']}", path=t["path"], arm=t["arm"], file=os.path.relpath(t["file"], ROOT),
                             pub_rms=t["rms"], valid=t["valid"]))
            print(gate, t["file"][-40:], round(s["prereg"], 3), flush=True)


def collect_m11(rows):
    d = os.path.join(ROOT, "results", "M11")
    man = json.load(open(os.path.join(d, "manifest.json")))
    skip = man["protocol"]["discard_s"]
    for tr in man["plan"]:
        if tr["pilot"] or not os.path.exists(os.path.join(d, tr["file"])):
            continue
        f = os.path.join(d, tr["file"])
        s = score_file(f, skip)
        rows.append(dict(s, group="m11", block=tr["block"], path=tr["path"], arm=tr["mode"], file=os.path.relpath(f, ROOT)))
        print("m11", tr["file"], round(s["prereg"], 3), flush=True)


M10_SKIP = 8.0   # reproduces the published M10 numbers (sine PID 4.97, PRED 2.39; random 1.83 / 1.07); skip 3 differs by <=0.05


def collect_m10(rows):
    pat = re.compile(r"(sine|random)-(PID|PRED)-(.+)-(\d{8}-\d{6})\.csv$")
    for f in sorted(glob.glob(os.path.join(ROOT, "results", "M10", "**", "*.csv"), recursive=True)):
        m = pat.search(os.path.basename(f))
        if not m or "m8re" in f or "dbdef" in m[3] or "t6" in m[3]:
            continue
        path, mode, label = m[1], m[2], m[3]
        label = re.sub(r"-8_120$", "", label)                          # PID label carries its gains, PRED does not
        s = score_file(f, M10_SKIP, window_zero=False)
        sset = os.path.basename(os.path.dirname(f))
        rows.append(dict(s, group="m10", block=f"{sset}:{label}", path=path, arm=mode, file=os.path.relpath(f, ROOT)))
        print("m10", os.path.basename(f), round(s["prereg"], 3), flush=True)


# ----------------------------------------------------------------------------- statistics
rng = np.random.default_rng(20261224)


def ci_pairs(d, n=10000):
    return np.percentile(rng.choice(d, (n, len(d))).mean(1), [2.5, 97.5])


def ci_blocks(d, b, n=10000):
    ub = sorted(set(b))
    g = [d[np.array(b) == u].mean() for u in ub]
    idx = rng.integers(0, len(ub), (n, len(ub)))
    return np.percentile(np.array(g)[idx].mean(1), [2.5, 97.5]), len(ub)


def pairs(rows, group, x, y, paths, key):
    cell = {}
    for r in rows:
        if r["group"] == group and r["path"] in paths and r["arm"] in (x, y) and np.isfinite(r[key]):
            cell.setdefault((r["block"], r["path"]), {}).setdefault(r["arm"], r[key])      # first trial of a cell, as the gate analyses
    ks = sorted(k for k, v in cell.items() if x in v and y in v)
    return np.array([cell[k][x] - cell[k][y] for k in ks]), [k[0] for k in ks]


def test(rows, group, x, y, paths, key):
    d, b = pairs(rows, group, x, y, paths, key)
    if len(d) < 3:
        return None
    try:
        p = T.wilcoxon_less_exact(d)[1]
    except Exception:
        p = math.nan
    cb, nb = ci_blocks(d, b)
    cp = ci_pairs(d)
    return dict(n=len(d), nb=nb, mean=float(d.mean()), med=float(np.median(d)), ci=cp.tolist(), cib=cb.tolist(), p=float(p))


def cell(t):
    if t is None:
        return "n/a"
    ok = "**" if t["ci"][1] < 0 and t["cib"][1] < 0 else ("*" if t["ci"][1] < 0 else "")
    return f"{t['mean']:+.3f} [{t['ci'][0]:+.2f},{t['ci'][1]:+.2f}] b[{t['cib'][0]:+.2f},{t['cib'][1]:+.2f}] p={t['p']:.3f}{ok}"


GATE_GROUPS = {
    "g9": [("moving (rand1, rand2, sine12)", ("rand1", "rand2", "sine12")), ("random", ("rand1", "rand2")), ("sine12", ("sine12",)), ("still6", ("still6",))],
    "g10": [("moving, in-family (sine30, rand3, rand4)", ("sine30", "rand3", "rand4")), ("random (rand3, rand4)", ("rand3", "rand4")), ("sine30", ("sine30",)),
            ("out-of-family (sine07, tri20, hm1, hm2)", ("sine07", "tri20", "hm1", "hm2")), ("still4", ("still4",))],
    "g11": [("moving, all", ("sine30", "rand3", "rand4", "sine07", "hm1", "hm2")), ("random (rand3, rand4)", ("rand3", "rand4")), ("sine30", ("sine30",)),
            ("out-of-family (sine07, hm1, hm2)", ("sine07", "hm1", "hm2")), ("still4", ("still4",))],
}


def report(rows, md):
    L = ["# Rescoring M10, M11 and gates 9-11 (AUDIT 2026-12-24, post hoc)", "",
         "Cells: mean paired difference (first minus second, deg; negative = the first controller is better), 95 % bootstrap CI over pairs "
         "(as the gate analyses), `b[..]` = CI with whole blocks resampled (pairs in a block share a boot, so this is the stricter one), "
         "one-sided exact Wilcoxon p. `*` = pair CI below 0, `**` = both CIs below 0. No multiplicity correction here: read the pattern across scores, not single p values.", ""]

    def block(title, group, x, y, groups, scores=SCORES, sub="", rows_=None):
        L.extend([f"### {title}", sub, "", "| path group | " + " | ".join(scores) + " |", "|---|" + "---|" * len(scores)])
        for name, paths in groups:
            L.append(f"| {name} | " + " | ".join(cell(test(rows_ if rows_ is not None else rows, group, x, y, paths, k)) for k in scores) + " |")
        L.append("")

    L.append("## Claim 1: PI + predictor beats PI (PRED - PID)")
    m10 = [("sine (15 deg, 0.25 Hz)", ("sine",)), ("random seed 1", ("random",))]
    head = [r for r in rows if r["group"] == "m10" and r["block"].split(":")[0] in ("M10", "m9gate")]
    block("M10 headline sets pooled (a15 + m9gate, the two sets in Learning/M10.md)", "m10", "PRED", "PID", m10, rows_=head,
          sub="Pairs are (set, repeat), 6 per path. The M10 published score is trial-mean-removed RMS, so `prereg` = `nomean` there. "
              "The night c- set is shown separately: its random PRED r1 contains a stall (pan stuck near -10 deg from 12 to 16 s) that makes it 4.1 deg here.")
    for sset, lab in (("M10", "a15 set: PID 15/120 DB 0"), ("m9gate", "m9gate: PID 8/120 DB 1.0 (final gate)"), ("night", "night c-: PID 8/120")):
        sub = [dict(r, group="m10s") for r in rows if r["group"] == "m10" and r["block"].startswith(sset + ":")]
        block(f"M10 subset, {lab}", "m10s", "PRED", "PID", m10, rows_=sub)
    m11 = [("moving (sine15, rand1, rand2)", ("sine15", "rand1", "rand2")), ("sine15", ("sine15",)), ("random", ("rand1", "rand2")), ("still8", ("still8",))]
    block("M11 (PID, PRED, RL arms; PRED - PID)", "m11", "PRED", "PID", m11)
    L.append("## Claim 2: retuned classic S beats shipped PRED A (S - A)")
    for g, gr in GATE_GROUPS.items():
        block(f"Gate {g[1:]}", g, "S", "A", gr)
    L.append("## Claim 3: learned MLP L vs retuned classic S (L - S)")
    for g, gr in GATE_GROUPS.items():
        block(f"Gate {g[1:]}", g, "L", "S", gr)
    L.append("## Still-dot bar (registered H3: upper CI end of X - A must be <= +0.10 deg; X = S or L, A = shipped PRED)")
    L.extend(["| gate | X | " + " | ".join(SCORES) + " |", "|---|---|" + "---|" * len(SCORES)])
    for g, sp in (("g9", "still6"), ("g10", "still4"), ("g11", "still4")):
        for x in ("S", "L"):
            L.append(f"| {g} {sp} | {x} | " + " | ".join(cell(test(rows, g, x, "A", (sp,), k)) for k in SCORES) + " |")
    L.append("")
    L.append("## Zeroing check: how still were the zero windows, per gate and arm")
    L.extend(["| set | arm | trials | windows with pan p-p > 1 deg | median p-p (deg) | mean zero shift (deg) |", "|---|---|---|---|---|---|"])
    for g in ("g9", "g10", "g11", "m11"):
        for a in ("A", "S", "L") if g != "m11" else ("PID", "PRED", "RL"):
            rs = [r for r in rows if r["group"] == g and r["arm"] == a]
            ptp = [x for r in rs for x in r["win_ptp"]]
            if ptp:
                L.append(f"| {g} | {a} | {len(rs)} | {100 * np.mean(np.array(ptp) > 1):.0f} % of {len(ptp)} | {np.median(ptp):.1f} | {np.nanmean([r['zero_shift'] for r in rs]):+.2f} |")
    L.append("")
    open(md, "w").write("\n".join(L))
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("score", "report"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "AUDIT", "rescore_gates_trials.json"))
    ap.add_argument("--trials", default=os.path.join(ROOT, "results", "AUDIT", "rescore_gates_trials.json"))
    ap.add_argument("--md", default=os.path.join(ROOT, "results", "AUDIT", "rescore_gates.md"))
    a = ap.parse_args()
    if a.mode == "score":
        rows = []
        collect_gates(rows)
        collect_m11(rows)
        collect_m10(rows)
        json.dump(rows, open(a.out, "w"), indent=0)
    else:
        report(json.load(open(a.trials)), a.md)


if __name__ == "__main__":
    main()
