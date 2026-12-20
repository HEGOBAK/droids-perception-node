"""M8: read a target_screen.py log (M7 binary link) and sync the Mac clock to the ESP32's esp_timer clock.

Log rows (see serial_link.py): kind = frame (screen flip, host_t + bearing), serial (decoded frame as JSON, or a
TEXT line), sent (a line we wrote). Host time = time.perf_counter() seconds. Device time = esp_timer seconds.

Clock sync with "PING n" / "PONG n t_esp_us" (firmware: commands.c answers on the reader task):
    T1 = host time of the write, T4 = host time the PONG was read, t = esp_timer when the PING line was complete.
    t happened at host time  E = (T1 + T4)/2 + (ser_fwd - ser_ret)/2   with ser_* = bytes * 10 / baud:
    the request is short, the reply is a 30-byte frame, and at 115200 baud that skew is ~1 ms: not negligible.
    offset = t - E (esp minus host). USB/queueing delays only ever lengthen one leg, so keep the lowest-RTT pings.
    A group of pings before the run and one after fit a straight line (crystal drift ~20 ppm = 1.2 ms/min).
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from analyze_tracking import read_log  # noqa: E402

END_BASE = 1000          # ping numbers >= END_BASE were sent after the run (target_screen.PingSender)
BAUD_DEFAULT = 115200    # UART0 console baud (sdkconfig default); override with --baud
KEEP = 10                # lowest-RTT pings kept per group


class Run:
    """One log: meta, frame rows, decoded samples, text lines, sent lines, pings."""

    def __init__(self, path):
        self.path = path
        self.meta, rows = read_log(path)
        fr = [r for r in rows if r["kind"] == "frame"]
        self.ft = np.array([float(r["host_t"]) for r in fr])
        self.fb = np.array([float(r["bearing_deg"]) for r in fr])
        self.fphase = np.array([r["phase"] for r in fr])
        self.sent = [(float(r["host_t"]), r["line"]) for r in rows if r["kind"] == "sent"]
        self.texts, samples = [], []
        for r in rows:
            if r["kind"] != "serial":
                continue
            line = r["line"]
            if line.startswith("{"):
                d = json.loads(line)
                if d.get("kind", "sample") == "sample":
                    d["host_t"] = float(r["host_t"])
                    samples.append(d)
            else:
                self.texts.append((float(r["host_t"]), line))
        self.samples = samples
        self.n = len(samples)

    # ---- columns
    def col(self, name, dtype=float):
        return np.array([(s[name] if s.get(name) is not None else math.nan) for s in self.samples], dtype=dtype)

    @property
    def t(self):                         # esp_timer seconds (u32 wrap and reboots handled by telemetry.Parser)
        return self.col("time_s")

    @property
    def resets(self):                    # RESET_REASON lines seen DURING the log = board reboots mid-log
        return [int(l.split(",")[1]) for _, l in self.texts if l.startswith("RESET_REASON,")]

    @property
    def segments(self):
        return 1 + sum(1 for s in self.samples[1:] if s.get("new_segment"))

    def command(self):
        """The TEST line sent for this log, e.g. ('STEP', 5.0) / ('REV', None) / ('HOLD', 0.0), or None."""
        for _, line in self.sent:
            p = line.split()
            if len(p) >= 2 and p[0] == "TEST":
                return p[1], (float(p[2]) if len(p) > 2 and p[1] != "OFF" else None)
        return None

    def kind(self):
        """latency | scale | still | step | rev | poke (from meta.label, else from what was sent and drawn)."""
        label = (self.meta.get("label") or os.path.basename(self.path)).lower()
        for k in ("latency", "scale", "still", "step", "rev", "poke"):
            if k in label:
                return k
        cmd = self.command()
        if cmd and cmd[0] in ("STEP", "REV"):
            return cmd[0].lower()
        return {"step": "latency", "sine": "scale", "still": "still"}.get(self.meta.get("path", {}).get("path"))


# ----------------------------------------------------------------------------------------------- pings

def ping_pairs(run, baud=BAUD_DEFAULT):
    """[(n, T1, T4, t_esp_s, ser_skew_s)] for every PING that got its PONG."""
    sent = {}
    for t, line in run.sent:
        if line.startswith("PING "):
            try:
                sent[int(line.split()[1])] = (t, len(line) + 1)
            except ValueError:
                pass
    out = []
    for t4, line in run.texts:
        p = line.split()
        if len(p) == 3 and p[0] == "PONG":
            try:
                n, t_us = int(p[1]), int(p[2])
            except ValueError:
                continue
            if n in sent:
                t1, req_bytes = sent.pop(n)
                skew = (req_bytes - (6 + len(line.encode()))) * 10.0 / baud / 2.0     # (ser_fwd - ser_ret)/2
                out.append((n, t1, t4, t_us / 1e6, skew))
    return out


class Clock:
    """esp_timer seconds -> host perf_counter seconds."""

    def __init__(self, groups):
        # groups: [(t_esp_center, offset_s, rtt_min_s, spread_s)] with offset = esp - host
        self.groups = groups
        xs = [g[0] for g in groups]
        ys = [g[1] for g in groups]
        if len(groups) >= 2 and xs[-1] - xs[0] > 5.0:
            self.slope, self.icpt = np.polyfit(xs, ys, 1)      # offset(t) = icpt + slope * t
        else:
            self.slope, self.icpt = 0.0, float(np.mean(ys))
        self.rtt_min = min(g[2] for g in groups)
        self.spread = max(g[3] for g in groups)
        self.drift_ppm = self.slope * 1e6

    def offset(self, t_esp):
        return self.icpt + self.slope * np.asarray(t_esp, dtype=float)

    def esp_to_host(self, t_esp):
        return np.asarray(t_esp, dtype=float) - self.offset(t_esp)

    def host_to_esp(self, t_host):
        t_host = np.asarray(t_host, dtype=float)
        t = t_host + self.icpt
        return t + self.slope * t                              # one fixed-point step is plenty (slope ~ 1e-5)


def fit_clock(run, baud=BAUD_DEFAULT, keep=KEEP):
    pairs = ping_pairs(run, baud)
    if not pairs:
        raise ValueError(f"{run.path}: no PING/PONG pairs (run target_screen.py with --sync 40)")
    groups = []
    for sel in (lambda n: n < END_BASE, lambda n: n >= END_BASE):
        g = [p for p in pairs if sel(p[0])]
        if len(g) < 3:
            continue
        g.sort(key=lambda p: p[2] - p[1])                      # by RTT
        g = g[:max(3, min(keep, len(g)))]
        off = np.array([p[3] - ((p[1] + p[2]) / 2 + p[4]) for p in g])
        groups.append((float(np.mean([p[3] for p in g])), float(np.median(off)), float(g[0][2] - g[0][1]),
                       float(np.std(off))))
    if not groups:
        raise ValueError(f"{run.path}: fewer than 3 usable PONGs in each group")
    return Clock(groups)
