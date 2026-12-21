"""M14 gate 1 analysis (definitions in docs/M14/GATE1_PREREG.md). Usage: m14_gate1_analyze.py results/M14/gate1/<tag> [--T-mid-ms ...]

Prints a short metric summary and writes summary.json + fig_*.png next to the data. Labels = Mac schedule (evaluation only)."""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m14_frames as mf  # noqa: E402


def _label(mask):
    """8-connected components (small images): returns labels (0 = background) and count."""
    lab = np.zeros(mask.shape, int); n = 0
    h, w = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if lab[y0, x0]:
            continue
        n += 1; st = [(y0, x0)]; lab[y0, x0] = n
        while st:
            y, x = st.pop()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n; st.append((yy, xx))
    return lab, n


def _rank(x):
    x = np.asarray(x, float); o = np.argsort(x, kind="mergesort"); r = np.empty(len(x)); r[o] = np.arange(len(x))
    for u in np.unique(x):
        m = x == u
        if m.sum() > 1:
            r[m] = r[m].mean()
    return r


def spearman(a, b):
    ra, rb = _rank(a), _rank(b)
    return float(np.corrcoef(ra, rb)[0, 1])


def mannwhitney_greater(x, y):
    """one-sided p that x is stochastically greater than y (normal approx with tie correction)."""
    x, y = np.asarray(x, float), np.asarray(y, float); n1, n2 = len(x), len(y)
    r = _rank(np.concatenate([x, y])) + 1
    U = r[:n1].sum() - n1 * (n1 + 1) / 2
    _, cnt = np.unique(np.concatenate([x, y]), return_counts=True)
    N = n1 + n2
    sd = np.sqrt(n1 * n2 / 12 * ((N + 1) - (cnt ** 3 - cnt).sum() / (N * (N - 1))))
    z = (U - n1 * n2 / 2 - 0.5) / sd
    from math import erfc, sqrt
    return 0.5 * erfc(z / sqrt(2))


def theta_vec(t, v, c, A):
    """schedule bearing at host times t (array) for a block that started at 0 with speed v."""
    if v == 0:
        return np.full_like(t, c), np.zeros_like(t)
    u = np.mod(v * t, 4 * A)
    up = u < 2 * A
    return np.where(up, c - A + u, c + A - (u - 2 * A)), np.where(up, v, -v)


def blob_feats(payload, w=160, h=120):
    rgb = mf.rgb565_to_rgb(payload, w, h).astype(float)
    red = rgb[..., 0] - 0.5 * (rgb[..., 1] + rgb[..., 2])
    red = red - np.median(red)
    pk = red.max()
    out = dict(valid=False, peak=pk)
    if pk < 25:
        return out
    lab, n = _label(red >= 0.5 * pk)
    if n == 0:
        return out
    sizes = np.array([(lab == k_).sum() for k_ in range(1, n + 1)], float)
    k = int(np.argmax(sizes)) + 1
    ys, xs = np.nonzero(lab == k)
    out.update(npix=int(sizes[k - 1]))
    if sizes[k - 1] < 40 or xs.min() == 0 or xs.max() == w - 1 or ys.min() == 0 or ys.max() == h - 1:
        return out
    y0, y1, x0, x1 = max(ys.min() - 6, 0), min(ys.max() + 7, h), max(xs.min() - 6, 0), min(xs.max() + 7, w)
    if x0 == 0 or x1 == w:
        return out
    wt = np.clip(red[y0:y1, x0:x1] - 0.2 * pk, 0, None)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    s = wt.sum()
    cx, cy = (wt * xx).sum() / s, (wt * yy).sum() / s
    sx2, sy2 = (wt * (xx - cx) ** 2).sum() / s, (wt * (yy - cy) ** 2).sum() / s
    sxy = (wt * (xx - cx) * (yy - cy)).sum() / s
    skx = (wt * (xx - cx) ** 3).sum() / s / sx2 ** 1.5
    out.update(valid=True, cx=cx, cy=cy, sx2=sx2, sy2=sy2, sxy=sxy, skx=skx, mass=s)
    return out


STAMP = 'fend'
TAU_SHIFT = 0.0
LAST_ROWS = []


def load(d):
    z = np.load(os.path.join(d, "frames.npz"))
    meta = json.load(open(os.path.join(d, "meta.json")))
    fl = np.load(os.path.join(d, "flips.npy"))
    return z["raw"], z["hdr"], fl, meta


def still_baseline(dirs):
    """position-dependent static blob variance: linear fit of sx2, sy2 against centroid x over still-dot sessions."""
    cx, sx2, sy2 = [], [], []
    for d in dirs:
        raw, hdr, fl, meta = load(d)
        for i in range(len(raw)):
            if hdr[i, 0] < meta["blocks"][0]["t_start"] + 0.5:
                continue
            f = blob_feats(raw[i].tobytes())
            if f["valid"]:
                cx.append(f["cx"]); sx2.append(f["sx2"]); sy2.append(f["sy2"])
    cx = np.array(cx)
    return dict(bx=np.polyfit(cx, sx2, 1).tolist(), by=np.polyfit(cx, sy2, 1).tolist(), n=len(cx),
                resid_sx=float(np.std(np.array(sx2) - np.polyval(np.polyfit(cx, sx2, 1), cx))), cx_range=[float(cx.min()), float(cx.max())])


def analyze(d, base, frozen=None):
    raw, hdr, fl, meta = load(d)
    args = meta["args"]
    c, A = args["center"], args["span"]
    n = len(raw)
    F = [blob_feats(raw[i].tobytes()) for i in range(n)]
    valid = np.array([f["valid"] for f in F])
    t_mac, t_us = (hdr[:, 8] if STAMP == 'hdr' else hdr[:, 0]), hdr[:, 2] / 1e6
    b, a0 = np.polyfit(t_us, t_mac, 1)
    res = t_mac - (a0 + b * t_us)
    keep = res <= np.quantile(res, 0.5)
    b, a0 = np.polyfit(t_us[keep], t_mac[keep], 1)
    t_cam0 = a0 + b * t_us
    blocks = meta["blocks"]
    slow = [bl for bl in blocks if 10 <= bl["speed"] <= 40]
    taus = np.arange(-1.0, 3.0, 0.005)

    def block_theta(bl, t_host):
        return theta_vec(t_host - bl["t_start"], bl["speed"], c, A)

    def cost(tau, ret_fit=False):
        X, Y = [], []
        for bl in slow:
            for i in np.nonzero(valid)[0]:
                t = t_cam0[i] - tau
                if bl["t_start"] + 0.3 < t < bl["t_end"] - 0.3:
                    X.append(block_theta(bl, np.array([t]))[0][0]); Y.append(F[i]["cx"])
        X, Y = np.array(X), np.array(Y)
        if len(X) < 10:
            return (np.inf, None, len(X)) if ret_fit else np.inf
        p = np.polyfit(X, Y, 1)
        r = np.mean((Y - np.polyval(p, X)) ** 2)
        return (r, p, len(X)) if ret_fit else r
    costs = np.array([cost(t) for t in taus])
    j = int(np.nanargmin(costs)); tau = taus[j]
    tau_fit = tau
    ok = costs <= costs[j] * 1.05
    lo = hi = j
    while lo > 0 and ok[lo - 1]:
        lo -= 1
    while hi < len(taus) - 1 and ok[hi + 1]:
        hi += 1
    tau_err = max(taus[hi] - tau, tau - taus[lo]) + 1 / 60
    r, p, npts = cost(tau, True)
    tau = tau + TAU_SHIFT
    px_per_deg = abs(p[0]) if frozen is None else frozen["px_per_deg"]
    print(f"SYNC tau={tau * 1e3:.0f} ms err(5% cost window + 1/60 s)=+-{tau_err * 1e3:.0f} ms  px/deg(measured here)={abs(p[0]):.2f} centroid fit rms={np.sqrt(r):.2f}px n={npts}")
    exp_T = 0.10 if frozen is None else frozen["T_eff_s"]

    def label(exp_T):
        rows = []
        for i in np.nonzero(valid)[0]:
            t = t_cam0[i] - tau
            for bl in blocks:
                if bl["t_start"] + 0.2 < t - exp_T / 2 and t + exp_T / 2 < bl["t_end"]:
                    tt = np.array([t - exp_T / 2, t, t + exp_T / 2])
                    th, vv = block_theta(bl, tt)
                    f = F[i]
                    r_ = dict(i=i, block=bl["idx"], speed=bl["speed"], rep=bl["rep"], v=abs(vv[1]), vs=vv[1], leg=bool(np.all(vv == vv[0])), th=th[1],
                              cx=f["cx"], sxy=f["sxy"], skx=f["skx"], sx2=f["sx2"], sy2=f["sy2"])
                    r_["Lx"] = float(np.sqrt(12 * max(0.0, f["sx2"] - np.polyval(base["bx"], f["cx"]))))
                    r_["Ly"] = float(np.sqrt(12 * max(0.0, f["sy2"] - np.polyval(base["by"], f["cx"]))))
                    rows.append(r_)
                    break
        return rows
    rows = label(exp_T)
    if frozen is None:
        for it in range(3):
            use = [r_ for r_ in rows if r_["leg"] and 10 <= r_["speed"] <= 60]
            vpx = np.array([r_["v"] for r_ in use]) * px_per_deg; L = np.array([r_["Lx"] for r_ in use])
            exp_T = float(np.clip((vpx * L).sum() / (vpx * vpx).sum(), 0.01, 0.4)); rows = label(exp_T)
        T = exp_T
    else:
        T = frozen["T_eff_s"]
    G = [r_ for r_ in rows if r_["leg"]]
    global LAST_ROWS
    LAST_ROWS = G
    v = np.array([r_["v"] for r_ in G]); Lx = np.array([r_["Lx"] for r_ in G]); Ly = np.array([r_["Ly"] for r_ in G])
    rho_x, rho_y = spearman(v, Lx), spearman(v, Ly)
    vpx_all = v * px_per_deg
    T_fit = float((vpx_all * Lx).sum() / (vpx_all ** 2).sum())
    r2 = 1 - ((Lx - T * vpx_all) ** 2).sum() / ((Lx - Lx.mean()) ** 2).sum()
    print(f"FRAMES total={n} valid_blob={int(valid.sum())} labelled_in_leg={len(G)} bad_packets={meta['bad_packets']}")
    print(f"STREAK T_used={T * 1e3:.1f} ms (refit on this run {T_fit * 1e3:.1f} ms) R2={r2:.2f} rho_x={rho_x:.2f} rho_y(control)={rho_y:.2f}")
    tab = []
    still_L = [r_["Lx"] for r_ in G if r_["speed"] == 0]
    for s_ in sorted(set(r_["speed"] for r_ in G)):
        q = [r_ for r_ in G if r_["speed"] == s_]; Lq = np.array([r_["Lx"] for r_ in q])
        p_mw = mannwhitney_greater(Lq, still_L) if (s_ > 0 and still_L) else float("nan")
        tab.append((s_, len(q), float(np.median(Lq)), float(np.mean(Lq)), float(np.std(Lq)), p_mw))
        print(f"  v={s_:>5.0f} n={len(q):>3d} Lx median={np.median(Lq):5.2f} mean={np.mean(Lq):5.2f}+-{np.std(Lq):4.2f} px  expect v*T={s_ * px_per_deg * T:5.2f}  p(vs still)={p_mw:.2g}")
    sens = next((t[0] for t in tab if t[0] > 0 and t[5] < 0.01), None)
    # |v| from blur with frozen T (whole run is held out when frozen) -----------------------------------------
    S = [r_ for r_ in G if 20 <= r_["speed"] <= 130]
    err_blur = [r_["Lx"] / (T * px_per_deg) - r_["v"] for r_ in S]
    byi = {r_["i"]: r_ for r_ in rows}
    err_diff, err_blur_same = [], []
    for r_ in S:
        i = r_["i"]
        if (i - 1) in byi and hdr[i, 1] - hdr[i - 1, 1] == 1:
            q = byi[i - 1]
            tt = np.array([t_cam0[i - 1] - tau - T / 2, t_cam0[i] - tau + T / 2])
            if q["block"] == r_["block"] and r_["leg"] and q["leg"] and block_theta(blocks[r_["block"]], np.linspace(tt[0], tt[1], 9))[1].min() == block_theta(blocks[r_["block"]], np.linspace(tt[0], tt[1], 9))[1].max():
                dt = t_us[i] - t_us[i - 1]
                err_diff.append(abs(r_["cx"] - q["cx"]) / dt / px_per_deg - r_["v"]); err_blur_same.append(err_blur[S.index(r_)])
    rm = lambda e: float(np.sqrt(np.mean(np.square(e)))) if len(e) else float("nan")
    print(f"|v| RMSE 20-130 deg/s: blur single frame {rm(err_blur):.1f} (n={len(err_blur)}); on frames where differencing is valid (same leg): blur {rm(err_blur_same):.1f} vs differencing {rm(err_diff):.1f} (n={len(err_diff)})")
    # direction ------------------------------------------------------------------------------------------------
    D = [r_ for r_ in G if r_["speed"] >= 20]
    sgn = None
    if frozen is None:
        sgn = {k: float(np.sign(np.mean([np.sign(r_[k]) * np.sign(r_["vs"]) for r_ in D if r_["speed"] >= 40]))) or 1.0 for k in ("sxy", "skx")}
    else:
        sgn = frozen["dir_sign"]
    dacc = {k: float(np.mean([np.sign(r_[k]) * sgn[k] == np.sign(r_["vs"]) for r_ in D])) for k in ("sxy", "skx")}
    dbyspeed = {int(s_): round(float(np.mean([np.sign(r_["sxy"]) * sgn["sxy"] == np.sign(r_["vs"]) for r_ in D if r_["speed"] == s_])), 2) for s_ in sorted(set(r_["speed"] for r_ in D))}
    print(f"DIRECTION accuracy (chance .5) overall {dacc}; sxy by speed {dbyspeed}")
    still_cx = float(np.std([r_["cx"] for r_ in G if r_["speed"] == 0])) if still_L else float("nan")
    g0 = valid.sum() / n >= 0.9 and still_cx < 1.0 and len(G) >= 150 and meta["bad_packets"] <= 0.1 * n
    g1_orig = rho_x >= 0.8 and abs(rho_y) <= 0.3                      # as pre-registered
    top = max(r_["speed"] for r_ in G)
    dsy = float(np.mean([abs(np.sqrt(r_["sy2"]) - np.sqrt(np.polyval(base["by"], r_["cx"]))) for r_ in G if r_["speed"] == top]))   # |change of sigma_y| (px) at top speed, signed-agnostic
    lx_top = float(np.mean([r_["Lx"] for r_ in G if r_["speed"] == top]))
    y_ratio = dsy / lx_top if lx_top else float("nan")
    g1 = rho_x >= 0.8 and y_ratio <= 0.1                                # amendment 3 (effect-size control)
    print(f"G1 control: rho_y={rho_y:.2f} (original rule |rho_y|<=0.3 -> {g1_orig}); |d sigma_y| / x-streak at {top:.0f} deg/s = {dsy:.2f}/{lx_top:.2f} px (amendment-3 rule <=0.10 -> {g1})")
    g2 = rm(err_blur) <= 25
    g3 = sens is not None and sens <= 40
    print(f"GATES G0={g0} (valid blobs {valid.mean():.2f}, still cx std {still_cx:.2f}px, usable {len(G)})  G1={g1}  G2={g2} (RMSE {rm(err_blur):.1f})  G3={g3} (first sig. speed {sens})")
    out = dict(tau_s=float(tau), tau_err_s=float(tau_err), px_per_deg=float(px_per_deg), T_eff_s=float(T), T_refit_s=T_fit, R2=float(r2), rho_x=float(rho_x), rho_y=float(rho_y),
               rmse_blur=rm(err_blur), rmse_blur_same=rm(err_blur_same), rmse_diff=rm(err_diff), dir_acc=dacc, dir_by_speed=dbyspeed, dir_sign=sgn, table=tab,
               sens_speed=sens, n_labelled=len(G), still_cx_std=still_cx, gates=dict(G0=bool(g0), G1=bool(g1), G1_original_rule=bool(g1_orig), y_ratio=y_ratio, G2=bool(g2), G3=bool(g3)), frozen_used=frozen is not None)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    ax[0].scatter(v, Lx, s=8, label="x streak"); ax[0].scatter(v, Ly, s=8, label="y (control)")
    xs_ = np.linspace(0, max(v), 20); ax[0].plot(xs_, xs_ * px_per_deg * T, "k-", label=f"T={T * 1e3:.0f} ms")
    ax[0].set_xlabel("true speed (deg/s)"); ax[0].set_ylabel("streak length (px)"); ax[0].legend()
    ax[1].plot(taus * 1e3, costs); ax[1].axvline(tau * 1e3, c="r"); ax[1].set_xlabel("lag tau (ms)"); ax[1].set_ylabel("sync cost (px^2)")
    plt.tight_layout(); plt.savefig(os.path.join(d, "fig_streak.png"), dpi=120)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--still", nargs="+", help="still_pos_* dirs for the position-dependent baseline")
    ap.add_argument("--save-frozen", help="write frozen parameters (fit mode)")
    ap.add_argument("--frozen", help="load frozen parameters (confirmatory mode)")
    ap.add_argument('--stamp', default='fend', choices=['fend', 'hdr'], help='Mac-side frame stamp: end of transfer (default, used in gate 1) or header-line arrival')
    ap.add_argument('--tau-shift', type=float, default=0.0, help='sensitivity test: add this many seconds to the fitted tau')
    a = ap.parse_args()
    global STAMP, TAU_SHIFT
    STAMP = a.stamp
    TAU_SHIFT = a.tau_shift
    if a.frozen:
        fz = json.load(open(a.frozen)); base = fz["base"]
    else:
        fz = None; base = still_baseline(a.still)
        print(f"BASELINE from {len(a.still)} still sessions n={base['n']} cx {base['cx_range'][0]:.0f}..{base['cx_range'][1]:.0f} resid sd of sx2 {base['resid_sx']:.2f}")
    out = analyze(a.dir, base, fz)
    out["base"] = base
    if a.save_frozen:
        json.dump(dict(T_eff_s=out["T_eff_s"], px_per_deg=out["px_per_deg"], dir_sign=out["dir_sign"], base=base, tau_s=out["tau_s"], source=a.dir), open(a.save_frozen, "w"), indent=1)
    json.dump(out, open(os.path.join(a.dir, "summary.json"), "w"), indent=1, default=float)
    return 0


if __name__ == "__main__":
    sys.exit(main())
