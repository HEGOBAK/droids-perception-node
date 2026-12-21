"""M11 analysis of a run_trials.py session: paired comparison of the controllers.

    python3 host/analyze_trials.py results/M11 --pan pan
    python3 host/analyze_trials.py results/M11 --pan pan --drift-correct

1. Every trial → RMS and p95 |bearing − pan| with analyze_tracking.py, ignoring the first
   discard_s seconds of the run (from the protocol). Pilot blocks are left out.
2. Optional --drift-correct: the gyro-integrated pan angle drifts slowly. Each trial starts and
   ends with the dot at 0° (re-homing), so in the last second of each of those two still windows the
   pan should read 0°. (Needs rehome_s >= 1.5 s, otherwise that window is skipped.) A straight line through those readings (vs time) is the drift; it is
   subtracted from pan for the whole trial. (Assumes the controller holds 0° without steady error.)
3. Pairs: within one block and one path, the controllers saw the same target at about the same
   time → one paired difference per (block, path), e.g. RMS(RL) − RMS(PRED).
4. Each pre-registered hypothesis ("better" has a lower metric than "than") gets a one-sided
   Wilcoxon signed-rank test; the p-values are Holm-corrected together. Effect size = median
   paired difference with a bootstrap 95% CI.
Output: a markdown report (printed + <session>/analysis.md) and plots in figures/M11/.
"""
import argparse
import json
import math
import os
import types

import numpy as np

import analyze_tracking as at

COLORS = {0: "#257de0", 1: "#f47230", 2: "#00b894"}     # fixed order: 1st, 2nd, 3rd controller
STILL_WINDOW_S = 1.0


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("session", help="folder with manifest.json (e.g. results/M11)")
    p.add_argument("--pan", default="pan")
    p.add_argument("--time-col", default="time_s")
    p.add_argument("--valid-col")
    p.add_argument("--columns")
    p.add_argument("--pan-sign", type=float, default=1.0)
    p.add_argument("--drift-correct", action="store_true", help="remove linear pan drift (still windows)")
    p.add_argument("--metric", choices=["rms", "p95"], help="default: the protocol's metric (rms)")
    p.add_argument("--include-pilot", action="store_true", help="only for looking, never for the result")
    p.add_argument("--boot", type=int, default=10000, help="bootstrap resamples")
    p.add_argument("--boot-seed", type=int, default=0)
    p.add_argument("--fig-dir", default=os.path.join("figures", "M11"))
    p.add_argument("--md", help="report file (default <session>/analysis.md)")
    p.add_argument("--no-plot", action="store_true")
    return p.parse_args(argv)


# ================================================================= per trial

def tracking_args(a, discard_s):
    """The options analyze_tracking.tracking_error expects."""
    return types.SimpleNamespace(pan=a.pan, time_col=a.time_col, valid_col=a.valid_col, columns=a.columns,
                                 prefix="LOG,", pan_sign=a.pan_sign, pan_offset=0.0, skip=discard_s,
                                 display_lag_ms=0.0)


def drift_fix(log):
    """pan minus a line fitted through the still windows (last second of re-homing before and after)."""
    t, pan, ok = log["t"], log["pan"], log["valid"] & (log["truth"] == 0)
    xs, ys = [], []
    for phase in ("rehome", "done"):
        sel = ok & (log["phase"] == phase)
        if not sel.any() or np.ptp(t[sel]) < 1.5 * STILL_WINDOW_S:
            continue                                    # too short: the robot is still moving
        sel &= t >= t[sel].max() - STILL_WINDOW_S
        xs.append(t[sel])
        ys.append(pan[sel])
    if not xs:
        return pan                                      # no still window: nothing to correct
    x, y = np.concatenate(xs), np.concatenate(ys)
    if len(xs) == 1:
        return pan - np.mean(y)                          # one window: constant offset only
    slope, offset = np.polyfit(x - x.mean(), y, 1)
    return pan - (offset + slope * (t - x.mean()))


def mode_check(path, mode):
    """Share of decoded telemetry frames (JSON rows) whose 'mode' matches; None if none carry a mode."""
    _, rows = at.read_log(path)
    frames = [json.loads(r["line"]) for r in rows
              if r["kind"] == "serial" and r["phase"] == "run" and r["line"].startswith("{")]
    modes = [f.get("mode") for f in frames if f.get("kind", "sample") == "sample"]   # skip kind=obs
    modes = [m for m in modes if m is not None]
    return None if not modes else 100.0 * sum(str(m) == mode for m in modes) / len(modes)


def trial_results(session, manifest, a):
    p = manifest["protocol"]
    targs = tracking_args(a, p.get("discard_s", 0))
    results, missing = [], []
    for t in manifest["plan"]:
        if t["pilot"] and not a.include_pilot:
            continue
        path = os.path.join(session, t["file"])
        if not os.path.exists(path):
            missing.append(t["file"])
            continue
        r = at.tracking_error(path, targs, drift_fix if a.drift_correct else None)
        results.append(dict(t, rms=r["rms"], p95=r["p95"], mean=r["mean"], valid_pct=r["valid_pct"],
                            n=r["n"], mode_ok=mode_check(path, p.get("aliases", {}).get(t["mode"], t["mode"]))))
    return results, missing


# ================================================================= statistics

def signed_ranks(d):
    """Ranks of |d| (ties get the average rank), zeros already removed."""
    order = np.argsort(np.abs(d), kind="stable")
    ranks = np.empty(len(d))
    absd = np.abs(d)[order]
    i = 0
    while i < len(d):
        j = i
        while j + 1 < len(d) and absd[j + 1] == absd[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def wilcoxon_less_exact(d):
    """One-sided Wilcoxon signed-rank (H: median of d < 0), own code.
    Exact for n <= 50 (all 2^n sign patterns counted with dynamic programming; works with ties
    because ranks are doubled to integers), normal approximation above. Zeros are dropped."""
    d = np.asarray(d, dtype=float)
    d = d[d != 0]
    n = len(d)
    if n == 0:
        return math.nan, 1.0, "no non-zero pairs"
    r = signed_ranks(d)
    w_plus = float(r[d > 0].sum())
    if n <= 50:
        r2 = np.round(2 * r).astype(int)
        counts = np.zeros(r2.sum() + 1)
        counts[0] = 1.0
        for k in r2:                                    # each rank is either positive or not
            new = counts.copy()
            new[k:] += counts[:-k]                      # sums that include this rank
            counts = new
        p = counts[:int(round(2 * w_plus)) + 1].sum() / counts.sum()
        return w_plus, float(min(1.0, p)), "exact"
    mean = n * (n + 1) / 4
    _, tie_counts = np.unique(r, return_counts=True)
    var = n * (n + 1) * (2 * n + 1) / 24 - np.sum(tie_counts ** 3 - tie_counts) / 48
    z = (w_plus - mean + 0.5) / math.sqrt(var)          # +0.5 = continuity correction
    return w_plus, 0.5 * math.erfc(-z / math.sqrt(2)), "normal approx"


def wilcoxon_less(d):
    """scipy if installed, otherwise our own implementation (same answer, see tests)."""
    try:
        from scipy.stats import wilcoxon
    except ImportError:
        return wilcoxon_less_exact(d)
    d = np.asarray(d, dtype=float)
    if not np.any(d != 0):
        return math.nan, 1.0, "no non-zero pairs"
    res = wilcoxon(d, alternative="less", zero_method="wilcox")
    return float(res.statistic), float(res.pvalue), "scipy"


def holm(pvalues):
    """Holm step-down adjusted p-values (same order as given)."""
    m = len(pvalues)
    order = np.argsort(pvalues)
    adjusted, running = [0.0] * m, 0.0
    for k, i in enumerate(order):
        running = max(running, min(1.0, (m - k) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def bootstrap_median_ci(d, n_boot=10000, seed=0):
    d = np.asarray(d, dtype=float)
    if len(d) == 0:
        return math.nan, math.nan
    rng = np.random.default_rng(seed)
    meds = np.median(d[rng.integers(0, len(d), (n_boot, len(d)))], axis=1)
    return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def paired_differences(results, better, than, metric, paths=None):
    """{(block, path): metric[better] − metric[than]} for every unit that has both trials.
    paths: optional list of path names the hypothesis is restricted to (pre-registered)."""
    by = {(r["block"], r["path"], r["mode"]): r[metric] for r in results}
    units = sorted({(r["block"], r["path"]) for r in results if paths is None or r["path"] in paths})
    return {u: by[u + (better,)] - by[u + (than,)] for u in units
            if u + (better,) in by and u + (than,) in by
            and np.isfinite(by[u + (better,)]) and np.isfinite(by[u + (than,)])}


def run_hypothesis_tests(results, hypotheses, metric, alpha, n_boot, seed):
    tests = []
    for h in hypotheses:
        diffs = paired_differences(results, h["better"], h["than"], metric, h.get("paths"))
        d = np.array(list(diffs.values()))
        w, p, method = wilcoxon_less(d)
        lo, hi = bootstrap_median_ci(d, n_boot, seed)
        tests.append(dict(h, n=len(d), median=float(np.median(d)) if len(d) else math.nan,
                          ci=(lo, hi), W=w, p=p, method=method, diffs=diffs))
    for t, padj in zip(tests, holm([t["p"] for t in tests])):
        t["p_holm"] = padj
        t["reject"] = padj <= alpha
    return tests


# ================================================================= report

def markdown(results, tests, missing, protocol, metric, a):
    ctrl = protocol["controllers"]
    lines = [f"# M11 results: {protocol.get('name', '')}", "",
             f"Metric: **{metric}** of bearing − pan (deg), first {protocol.get('discard_s', 0)} s of each "
             f"trial discarded, pilot blocks {'INCLUDED (exploratory!)' if a.include_pilot else 'excluded'}, "
             f"drift correction {'on' if a.drift_correct else 'off'}. Trials analysed: {len(results)}, "
             f"missing: {len(missing)}.", "",
             "## Per controller (all paths, main blocks)", "",
             "| controller | trials | median RMS | median p95 | mean RMS |", "|---|---|---|---|---|"]
    for c in ctrl:
        rs = [r for r in results if r["mode"] == c]
        if rs:
            lines.append(f"| {c} | {len(rs)} | {np.median([r['rms'] for r in rs]):.3f} | "
                         f"{np.median([r['p95'] for r in rs]):.3f} | {np.mean([r['rms'] for r in rs]):.3f} |")
    lines += ["", "## Pre-registered hypotheses (one-sided Wilcoxon signed-rank, Holm-corrected)", "",
              "| hypothesis | pairs | median paired diff [95% CI] | W+ | p | p (Holm) | result |",
              "|---|---|---|---|---|---|---|"]
    for t in tests:
        lines.append(f"| {t['name']}: {t['better']} < {t['than']} | {t['n']} | {t['median']:+.3f} "
                     f"[{t['ci'][0]:+.3f}, {t['ci'][1]:+.3f}] | {t['W']:.1f} | {t['p']:.4f} | {t['p_holm']:.4f} | "
                     f"{'**supported**' if t['reject'] else 'not supported'} |")
    lines += ["", f"Test: {tests[0]['method'] if tests else '-'}. Paired diff = {metric}(better) − "
              f"{metric}(than): negative = 'better' tracks better.", ""]
    return "\n".join(lines + per_path_table(results, ctrl, metric) + notes(results, missing))


def per_path_table(results, ctrl, metric):
    lines = ["## Per path (descriptive, median " + metric + ")", "",
             "| path | " + " | ".join(ctrl) + " |", "|---" * (len(ctrl) + 1) + "|"]
    for path in sorted({r["path"] for r in results}):
        cells = []
        for c in ctrl:
            v = [r[metric] for r in results if r["path"] == path and r["mode"] == c]
            cells.append(f"{np.median(v):.3f}" if v else "-")
        lines.append(f"| {path} | " + " | ".join(cells) + " |")
    return lines + [""]


def notes(results, missing):
    lines = []
    low = [r["file"] for r in results if r["valid_pct"] < 90]
    if low:
        lines.append(f"- Trials with < 90 % valid rows: {', '.join(low)}")
    bad_mode = [r["file"] for r in results if r["mode_ok"] is not None and r["mode_ok"] < 90]
    if bad_mode:
        lines.append(f"- Telemetry mode ≠ commanded MODE in: {', '.join(bad_mode)}")
    if missing:
        lines.append(f"- Missing trials (not run or aborted): {', '.join(missing)}")
    return (["## Notes", ""] + lines + [""]) if lines else []


# ================================================================= plots

def plot_all(results, tests, protocol, metric, fig_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(fig_dir, exist_ok=True)
    out1 = plot_by_controller(plt, results, protocol["controllers"], metric, fig_dir)
    out2 = plot_differences(plt, tests, metric, fig_dir)
    return [out1, out2]


def plot_by_controller(plt, results, ctrl, metric, fig_dir):
    """One grey line per (block, path) joining its controllers; coloured dots; black bar = median."""
    fig, ax = plt.subplots(figsize=(6, 4.5))
    by = {(r["block"], r["path"], r["mode"]): r[metric] for r in results}
    for unit in sorted({(r["block"], r["path"]) for r in results}):
        ys = [by.get(unit + (c,), np.nan) for c in ctrl]
        ax.plot(range(len(ctrl)), ys, color="#9c9c9c", lw=0.8, alpha=0.6, zorder=1)
    for i, c in enumerate(ctrl):
        ys = [r[metric] for r in results if r["mode"] == c]
        ax.scatter([i] * len(ys), ys, s=40, color=COLORS[i % 3], edgecolor="white", lw=1.5, zorder=2)
        if ys:
            ax.hlines(np.median(ys), i - 0.25, i + 0.25, color="black", lw=2, zorder=3)
    ax.set_xticks(range(len(ctrl)), ctrl)
    ax.set_ylabel(f"{metric} |bearing − pan| (°)")
    ax.set_title("Tracking error per trial (lines join paired trials)")
    ax.grid(True, axis="y", alpha=0.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    out = os.path.join(fig_dir, f"{metric}_by_controller.png")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return out


def plot_differences(plt, tests, metric, fig_dir):
    """Paired differences per hypothesis: dots, median and bootstrap 95% CI, zero line."""
    fig, ax = plt.subplots(figsize=(6, 1.2 + 1.1 * max(1, len(tests))))
    for k, t in enumerate(tests):
        d = np.array(list(t["diffs"].values()))
        jitter = np.random.default_rng(k).uniform(-0.12, 0.12, len(d))
        ax.scatter(d, k + jitter, s=22, color="#257de0", alpha=0.7, edgecolor="white", lw=1)
        ax.errorbar(t["median"], k, xerr=[[t["median"] - t["ci"][0]], [t["ci"][1] - t["median"]]],
                    fmt="D", color="black", capsize=4, ms=6)
    ax.axvline(0, color="#9c9c9c", lw=1)
    ax.set_yticks(range(len(tests)), [f"{t['name']}: {t['better']} − {t['than']}\np(Holm) {t['p_holm']:.3g}"
                                      for t in tests])
    ax.set_xlabel(f"paired difference in {metric} (°), negative = first is better")
    ax.grid(True, axis="x", alpha=0.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    out = os.path.join(fig_dir, f"{metric}_paired_differences.png")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return out


# ================================================================= main

DEFAULT_HYPOTHESES = [{"name": "H1", "better": "RL", "than": "PRED"},
                      {"name": "H2", "better": "PRED", "than": "PID"}]


def main(argv=None):
    a = parse_args(argv)
    with open(os.path.join(a.session, "manifest.json")) as f:
        manifest = json.load(f)
    protocol = manifest["protocol"]
    metric = a.metric or protocol.get("metric", "rms")
    results, missing = trial_results(a.session, manifest, a)
    tests = run_hypothesis_tests(results, protocol.get("hypotheses", DEFAULT_HYPOTHESES), metric,
                            protocol.get("alpha", 0.05), a.boot, a.boot_seed)
    report = markdown(results, tests, missing, protocol, metric, a)
    print(report)
    md = a.md or os.path.join(a.session, "analysis.md")
    with open(md, "w") as f:
        f.write(report)
    print(f"report → {md}")
    if not a.no_plot:
        print("plots →", ", ".join(plot_all(results, tests, protocol, metric, a.fig_dir)))
    return {"results": results, "tests": tests, "missing": missing}


if __name__ == "__main__":
    main()
