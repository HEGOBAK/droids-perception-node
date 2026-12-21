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


def load(d):
    z = np.load(os.path.join(d, "frames.npz"))
    meta = json.load(open(os.path.join(d, "meta.json")))
    fl = np.load(os.path.join(d, "flips.npy"))
    return z["raw"], z["hdr"], fl, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    a = ap.parse_args()
    raw, hdr, fl, meta = load(a.dir)
    args = meta["args"]
    c, A = args["center"], args["span"]
    n = len(raw)
    F = [blob_feats(raw[i].tobytes()) for i in range(n)]
    valid = np.array([f["valid"] for f in F])
    t_mac, t_us = hdr[:, 0], hdr[:, 2] / 1e6
    # ESP clock -> Mac clock: linear fit on the lower envelope (Mac receive time includes transfer delay, never negative)
    b, a0 = np.polyfit(t_us, t_mac, 1)
    res = t_mac - (a0 + b * t_us)
    keep = res <= np.quantile(res, 0.5)
    b, a0 = np.polyfit(t_us[keep], t_mac[keep], 1)
    t_cam0 = a0 + b * t_us            # frame stamp on the Mac clock up to a constant lag tau
    blocks = meta["blocks"]
    blk_of = np.full(n, -1)
    for bl in blocks:
        m = (t_cam0 - 2.0 > bl["t_start"]) & (t_cam0 - 2.0 < bl["t_end"] + 1.0)   # coarse; refined after tau
    # --- tau: slide the schedule against centroids over slow blocks (10..40 deg/s) --------------------------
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
    # the schedule is periodic-ish: restrict to physically plausible lag window (frame transfer 0.27 s + exposure + display)
    j = int(np.nanargmin(costs))
    tau = taus[j]
    ok = costs <= costs[j] * 1.05
    # contiguous range around the minimum
    lo = j
    while lo > 0 and ok[lo - 1]:
        lo -= 1
    hi = j
    while hi < len(taus) - 1 and ok[hi + 1]:
        hi += 1
    tau_err = max(taus[hi] - tau, tau - taus[lo]) + 1 / 60
    r, p, npts = cost(tau, True)
    px_per_deg = abs(p[0])
    rms_px = float(np.sqrt(r))
    print(f"SYNC tau={tau * 1e3:.0f} ms  err(5% cost window + 1/60 s)=+-{tau_err * 1e3:.0f} ms  px/deg={px_per_deg:.2f} centroid fit rms={rms_px:.2f} px (n={npts})")
    # --- label every valid frame -----------------------------------------------------------------------------
    exp_T = 0.10
    rows = []
    for it in range(3):
        rows = []
        for i in np.nonzero(valid)[0]:
            t = t_cam0[i] - tau
            for bl in blocks:
                if bl["t_start"] + 0.2 < t - exp_T / 2 and t + exp_T / 2 < bl["t_end"]:
                    tt = np.array([t - exp_T / 2, t, t + exp_T / 2])
                    th, vv = block_theta(bl, tt)
                    same_leg = bool(np.all(vv == vv[0]))
                    rows.append(dict(i=i, block=bl["idx"], speed=bl["speed"], rep=bl["rep"], attempt=bl["attempt"], v=abs(vv[1]), vs=vv[1], leg=same_leg,
                                     th=th[1], **{k: F[i][k] for k in ("cx", "cy", "sx2", "sy2", "sxy", "skx")}))
                    break
        still = [r_ for r_ in rows if r_["speed"] == 0]
        if len(still) < 5:
            print("too few still frames"); return 1
        s0x, s0y = np.median([r_["sx2"] for r_ in still]), np.median([r_["sy2"] for r_ in still])
        for r_ in rows:
            r_["Lx"] = float(np.sqrt(12 * max(0.0, r_["sx2"] - s0x)))
            r_["Ly"] = float(np.sqrt(12 * max(0.0, r_["sy2"] - s0y)))
        use = [r_ for r_ in rows if r_["leg"] and 10 <= r_["speed"] <= 60]
        if len(use) < 8:
            break
        vpx = np.array([r_["v"] for r_ in use]) * px_per_deg
        L = np.array([r_["Lx"] for r_ in use])
        T = float((vpx * L).sum() / (vpx * vpx).sum())      # slope through zero (s)
        exp_T = float(np.clip(T, 0.01, 0.4))
    # use-set for gates: frames wholly inside one constant-velocity leg (or still)
    G = [r_ for r_ in rows if r_["leg"]]
    v = np.array([r_["v"] for r_ in G]); Lx = np.array([r_["Lx"] for r_ in G]); Ly = np.array([r_["Ly"] for r_ in G])
    rho_x = spearman(v, Lx); rho_y = spearman(v, Ly)
    vpx_all = v * px_per_deg
    T_all = float((vpx_all * Lx).sum() / (vpx_all ** 2).sum()) if len(G) else float("nan")
    r2 = 1 - ((Lx - T_all * vpx_all) ** 2).sum() / ((Lx - Lx.mean()) ** 2).sum()
    print(f"FRAMES total={n} valid_blob={int(valid.sum())} labelled_in_leg={len(G)} bad_packets={meta['bad_packets']}  static sx0={np.sqrt(s0x):.2f}px sy0={np.sqrt(s0y):.2f}px")
    print(f"STREAK  T_eff(slope)={T_all * 1e3:.0f} ms (iterated window {exp_T * 1e3:.0f} ms)  R2(through 0)={r2:.2f}  rho_x={rho_x:.2f}  rho_y(control)={rho_y:.2f}")
    sp = sorted(set(r_["speed"] for r_ in G))
    tab = []
    for s_ in sp:
        q = [r_ for r_ in G if r_["speed"] == s_]
        Lq = np.array([r_["Lx"] for r_ in q])
        p_mw = mannwhitney_greater(Lq, [r_["Lx"] for r_ in G if r_["speed"] == 0]) if s_ > 0 else float("nan")
        tab.append((s_, len(q), float(np.median(Lq)), float(np.mean(Lq)), float(np.std(Lq)), p_mw))
        print(f"  v={s_:>5.0f}°/s n={len(q):>3d} L_x median={np.median(Lq):5.2f}px mean={np.mean(Lq):5.2f}±{np.std(Lq):4.2f}  expected(v*T)={s_ * px_per_deg * T_all:5.2f}px  MW p(vs still)={p_mw:.3g}")
    sens = next((t[0] for t in tab if t[0] > 0 and t[5] < 0.01), None)
    # --- held out velocity RMSE: fit T on rep A, test on rep B and vice versa ----------------------------------
    def fitT(S):
        vp = np.array([r_["v"] for r_ in S]) * px_per_deg; Lq = np.array([r_["Lx"] for r_ in S])
        return float((vp * Lq).sum() / (vp * vp).sum())
    err_blur, err_diff, n_pairs = [], [], 0
    for tr, te in (("A", "B"), ("B", "A")):
        S_tr = [r_ for r_ in G if r_["rep"] == tr and r_["speed"] > 0]
        S_te = [r_ for r_ in G if r_["rep"] == te and 20 <= r_["speed"] <= 130]
        if len(S_tr) < 8 or not S_te:
            continue
        Tt = fitT(S_tr)
        for r_ in S_te:
            err_blur.append(r_["Lx"] / (Tt * px_per_deg) - r_["v"])
    # differencing baseline on the same test frames: consecutive frames, both valid
    byi = {r_["i"]: r_ for r_ in rows}
    for r_ in G:
        if 20 <= r_["speed"] <= 130 and (r_["i"] - 1) in byi and hdr[r_["i"], 1] - hdr[r_["i"] - 1, 1] == 1:
            q = byi[r_["i"] - 1]
            dt = t_us[r_["i"]] - t_us[r_["i"] - 1]
            err_diff.append(abs(r_["cx"] - q["cx"]) / dt / px_per_deg - r_["v"]); n_pairs += 1
    rm = lambda e: float(np.sqrt(np.mean(np.square(e)))) if len(e) else float("nan")
    print(f"HELD-OUT |v| RMSE (20-130°/s): blur single frame {rm(err_blur):.1f}°/s (n={len(err_blur)})   centroid differencing {rm(err_diff):.1f}°/s (n={n_pairs})")
    # --- direction from blur asymmetry (sign convention learned on A, tested on B) ------------------------------
    dacc = []
    for tr, te in (("A", "B"), ("B", "A")):
        S_tr = [r_ for r_ in G if r_["rep"] == tr and r_["speed"] >= 40]; S_te = [r_ for r_ in G if r_["rep"] == te and r_["speed"] >= 40]
        if len(S_tr) < 8 or not S_te:
            continue
        for key in ("skx", "sxy"):
            sgn = np.sign(np.mean([np.sign(r_[key]) * np.sign(r_["vs"]) for r_ in S_tr])) or 1
            dacc.append((key, float(np.mean([np.sign(r_[key]) * sgn == np.sign(r_["vs"]) for r_ in S_te]))))
    print("DIRECTION accuracy (chance 0.5):", {k: round(np.mean([x for kk, x in dacc if kk == k]), 2) for k in ("skx", "sxy") if any(kk == k for kk, _ in dacc)})
    # exposure registers
    print(f"EXPOSURE regs: exp20={sorted(set(hdr[:, 3].astype(int)))[:4]} gain={sorted(set(hdr[:, 4].astype(int)))[:4]} vts={sorted(set(hdr[:, 5].astype(int)))} hts={sorted(set(hdr[:, 6].astype(int)))} manual={sorted(set(hdr[:, 7].astype(int)))}")
    still_cx = np.std([r_["cx"] for r_ in G if r_["speed"] == 0]) if any(r_["speed"] == 0 for r_ in G) else float("nan")
    # gates
    g0 = (valid.sum() / n >= 0.5) and still_cx < 1.0 and len(G) >= 150 and meta["bad_packets"] <= 0.1 * n
    g1 = rho_x >= 0.8 and abs(rho_y) <= 0.3
    g2 = rm(err_blur) <= 25
    g3 = sens is not None and sens <= 40
    print(f"GATES G0 data={g0} (still cx std {still_cx:.2f}px, usable {len(G)})  G1 exist={g1}  G2 held-out RMSE<=25: {g2}  G3 sensitivity@{sens}: {g3}   (G4 needs the manual-exposure sessions)")
    json.dump(dict(tau_s=tau, tau_err_s=tau_err, px_per_deg=px_per_deg, T_eff_s=T_all, R2=r2, rho_x=rho_x, rho_y=rho_y, rmse_blur=rm(err_blur), rmse_diff=rm(err_diff),
                   direction=dacc, table=tab, sens_speed=sens, n_labelled=len(G), still_cx_std=float(still_cx), gates=dict(G0=bool(g0), G1=bool(g1), G2=bool(g2), G3=bool(g3))),
              open(os.path.join(a.dir, "summary.json"), "w"), indent=1, default=float)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    ax[0].scatter(v, Lx, s=8, label="x streak"); ax[0].scatter(v, Ly, s=8, label="y (control)")
    xs_ = np.linspace(0, max(v) if len(v) else 1, 20); ax[0].plot(xs_, xs_ * px_per_deg * T_all, "k-", label=f"T={T_all * 1e3:.0f} ms")
    ax[0].set_xlabel("true speed (deg/s)"); ax[0].set_ylabel("streak length (px)"); ax[0].legend()
    ax[1].plot(taus * 1e3, costs); ax[1].axvline(tau * 1e3, c="r"); ax[1].set_xlabel("lag tau (ms)"); ax[1].set_ylabel("sync cost (px^2)")
    plt.tight_layout(); plt.savefig(os.path.join(a.dir, "fig_streak.png"), dpi=120)
    return 0


if __name__ == "__main__":
    sys.exit(main())
