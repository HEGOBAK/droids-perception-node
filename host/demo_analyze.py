"""Demo-run summary (not statistics): per clip valid %, peak |pan|, servo-update rate, pan peak-to-peak (still), RMS error after 3 s."""
import csv, json, sys, glob, os
import numpy as np

def load(path):
    fr, sm, acks = [], [], []
    with open(path, newline="", errors="replace") as f:
        for r in csv.reader(l for l in f if not l.startswith("#")):
            if len(r) < 7 or r[0] == "host_t": continue
            if r[3] == "frame" and r[2] == "run": fr.append((float(r[0]), float(r[1]), float(r[4])))
            elif r[3] == "serial":
                if r[6].startswith("{") and '"kind": "sample"' in r[6]:
                    try:
                        d = json.loads(r[6]); sm.append((float(r[0]), float(r[1]) if r[1] != "nan" else np.nan, r[2], d))
                    except ValueError: pass
                elif r[6].startswith("ACK"): acks.append(r[6])
    return np.array(fr), sm, acks

def summarize(path):
    fr, sm, acks = load(path)
    run = [(t, tt, d) for t, tt, ph, d in sm if ph == "run" and tt == tt]
    tt = np.array([x[1] for x in run]); pan = np.array([x[2]["pan"] for x in run]); th = np.array([x[2]["theta_cmd"] for x in run])
    ok = np.array([bool(x[2]["target_valid"]) for x in run])
    b = np.interp(tt, fr[:, 1], fr[:, 2])
    m = tt >= 3.0
    err = b - pan
    dth = np.abs(np.diff(th[m])); rate = np.sum(dth > 0.05) / (tt[m][-1] - tt[m][0])
    return dict(valid=100 * ok.mean(), peak_pan=np.abs(pan).max(), upd_per_s=rate, pan_pp=np.ptp(pan[m]), rms=np.sqrt(np.mean(err[m] ** 2)), mean_err=err[m].mean(), n=len(tt), acks=[a for a in acks if "FILT" in a or "DB" in a or "MODE" in a])

if __name__ == "__main__":
    for p in sorted(glob.glob(os.path.join(sys.argv[1], "D01-*.csv"))):
        s = summarize(p)
        print(f"{os.path.basename(p)[4:-4]:18s} valid {s['valid']:5.1f}%  peak|pan| {s['peak_pan']:5.1f}  upd/s {s['upd_per_s']:5.1f}  pan p-p {s['pan_pp']:4.1f}  rms {s['rms']:4.2f}  mean {s['mean_err']:+.2f}  n={s['n']}  {s['acks']}")
