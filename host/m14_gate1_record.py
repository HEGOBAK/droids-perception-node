"""M14 gate 1 recorder: constant-speed triangle sweeps of the red dot (Mac = LABELS ONLY) while the board streams raw frames.

    .venv/bin/python host/m14_gate1_record.py -D 250 --tag auto [--speeds 0 10 20 40 60 90 130] [--block-s 16] [--repeats 2]

Writes results/M14/gate1/<tag>/{frames.npz, flips.npy, meta.json, session.log}. Every attempt (incl. guard re-runs) is kept.
Pan stays still (firmware CAM_STREAM never starts the servo). Dot level 0.5 (rig rule), window re-raised before each block.
"""
import argparse
import json
import os
import random
import subprocess
import sys
import time
import types

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import m14_frames as mf          # noqa: E402
import target_paths as tp        # noqa: E402
import target_screen as ts       # noqa: E402


def raise_window():
    try:
        subprocess.run(["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {os.getpid()}) to true'],
                       timeout=5, capture_output=True)
    except Exception:
        pass


def theta(t, v, c, A):
    """Triangle wave between c-A and c+A at speed v (deg/s); returns (bearing, signed velocity)."""
    if v == 0:
        return c, 0.0
    u = (v * t) % (4 * A)
    return (c - A + u, v) if u < 2 * A else (c + A - (u - 2 * A), -v)


def dot_valid(payload, w=160, h=120):
    rgb = mf.rgb565_to_rgb(payload, w, h).astype(int)
    red = rgb[..., 0] - (rgb[..., 1] + rgb[..., 2]) // 2
    m = red > 0.5 * max(red.max(), 1)
    if red.max() < 25 or m.sum() < 40:
        return False
    ys, xs = np.nonzero(m)
    return xs.min() > 0 and xs.max() < w - 1 and ys.min() > 0 and ys.max() < h - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-D", "--distance-mm", type=float, required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--port", default="/dev/cu.usbmodem5B414838131")
    ap.add_argument("--baud", type=int, default=4000000)
    ap.add_argument("--speeds", type=float, nargs="+", default=[0, 10, 20, 40, 60, 90, 130])
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--block-s", type=float, default=16.0)
    ap.add_argument("--center", type=float, default=0.0, help="sweep centre bearing, deg")
    ap.add_argument("--span", type=float, default=16.0, help="sweep half-width, deg")
    ap.add_argument("--dot-level", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=14)
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--no-reset", action="store_true")
    a = ap.parse_args()
    out = os.path.join(HERE, "..", "results", "M14", "gate1", a.tag)
    os.makedirs(out, exist_ok=False)
    log = open(os.path.join(out, "session.log"), "w")

    def say(*x):
        s = time.strftime("%H:%M:%S ") + " ".join(str(i) for i in x)
        print(s, flush=True); log.write(s + "\n"); log.flush()

    import serial
    ser = serial.Serial(a.port, a.baud, timeout=0.05, dsrdtr=False, rtscts=False)
    if not a.no_reset:
        ser.dtr = False; ser.rts = True; time.sleep(0.1); ser.rts = False
    reader = mf.FrameReader(ser); reader.start()

    ns = types.SimpleNamespace(dry_run=False, windowed=False, size="800x600", display=None)
    pg, screen, vsync_ok = ts.open_display(ns)
    cal = json.load(open(os.path.join(HERE, "screen_cal.json")))
    W, H = screen.get_size()
    geom = tp.Geometry(W, cal["px_per_mm"], a.distance_mm, cal["center_offset_px"], 30.0, +1)
    maxb = geom.max_bearing()
    if a.center + a.span > maxb or a.center - a.span < -maxb:
        sys.exit(f"sweep {a.center}+-{a.span} does not fit on screen (max +-{maxb:.1f})")
    radius, dot_y = int(geom.radius_px), cal["dot_y"] or H // 2
    col = (int(255 * a.dot_level), 0, 0)
    say(f"display {W}x{H} vsync={vsync_ok} px_per_mm={cal['px_per_mm']:.3f} D={a.distance_mm} max_bearing={maxb:.1f} dot_y={dot_y}")

    rng = random.Random(a.seed)
    queue = [(v, r) for v in a.speeds for r in "AB"[:a.repeats]]
    rng.shuffle(queue)
    attempts = {}
    blocks, flips = [], []          # block: dict ; flip row: (t_flip, t_draw, block_idx, bearing, vel, x)
    t_wait = time.time()
    while not reader.frames and time.time() - t_wait < 20:
        pg.event.pump(); time.sleep(0.1)
    if not reader.frames:
        sys.exit("no frames from the board")
    say(f"first frame after {time.time() - t_wait:.1f} s; queue {queue}")

    def draw(x):
        screen.fill(ts.BACKGROUND)
        if x is not None:
            pg.draw.circle(screen, col, (int(round(x)), dot_y), radius)
        pg.display.flip()

    aborted = False
    while queue and not aborted:
        v, rep = queue.pop(0)
        key = (v, rep); attempts[key] = attempts.get(key, 0) + 1
        raise_window()
        # settle at centre, dot still, 2.5 s
        t0 = time.time()
        while time.time() - t0 < 2.5:
            for e in pg.event.get():
                if e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE:
                    aborted = True
            draw(geom.bearing_to_x(a.center))
        n0 = len(reader.frames)
        bi = len(blocks)
        tb0 = time.time()
        blocks.append(dict(idx=bi, speed=v, rep=rep, attempt=attempts[key], t_start=tb0, t_end=None, frames=None, valid_frac=None))
        while True:
            t_draw = time.time()
            t = t_draw - tb0
            if t >= a.block_s:
                break
            b, vel = theta(t, v, a.center, a.span)
            x = geom.bearing_to_x(b)
            draw(x)
            flips.append((time.time(), t_draw, bi, b, vel, x))
            for e in pg.event.get():
                if e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE:
                    aborted = True
            if aborted:
                break
        blocks[bi]["t_end"] = time.time()
        time.sleep(0.4)
        with reader.lock:
            fr = [f for f in reader.frames[n0:] if blocks[bi]["t_start"] - 0.5 < f[0]]
        vf = float(np.mean([dot_valid(f[2]) for f in fr])) if fr else 0.0
        blocks[bi].update(frames=len(fr), valid_frac=vf)
        say(f"block {bi} v={v} rep={rep} attempt={attempts[key]} frames={len(fr)} valid={vf:.2f}")
        if vf < 0.5 and not aborted:
            say("GUARD: dot not visible in >50% of frames -> block kept as failed attempt, re-queued")
            if attempts[key] <= a.max_retries:
                queue.append((v, rep))
            draw(geom.bearing_to_x(0)); time.sleep(0.5)
    draw(None)
    reader.stop_flag = True; time.sleep(0.3)
    pg.quit()

    fr = reader.frames
    hdr = np.array([(f[0], h["seq"], h["t_us"], h["exp20"], h["gain"], h["vts"], h["hts"], h["manual"], h.get("t_hdr", 0.0)) for f in fr for h in [f[1]]], dtype=np.float64)
    np.savez_compressed(os.path.join(out, "frames.npz"), raw=np.frombuffer(b"".join(f[2] for f in fr), np.uint8).reshape(len(fr), -1),
                        hdr=hdr, hdr_cols=np.array(["t_mac_recv", "seq", "t_us", "exp20", "gain", "vts", "hts", "manual", "t_mac_hdr"]))
    np.save(os.path.join(out, "flips.npy"), np.array(flips, dtype=np.float64))
    try:
        git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    except Exception:
        git = "?"
    json.dump(dict(args=vars(a), blocks=blocks, n_frames=len(fr), bad_packets=reader.bad, git=git, screen=[W, H], px_per_mm=cal["px_per_mm"],
                   dot_y=dot_y, radius_px=radius, flip_cols=["t_flip", "t_draw", "block", "bearing_deg", "vel_deg_s", "x_px"],
                   label_source="Mac schedule (theta(t) triangle wave); labels only, never used as run-time input"),
              open(os.path.join(out, "meta.json"), "w"), indent=1, default=str)
    say(f"saved {len(fr)} frames, {len(flips)} flips, bad packets {reader.bad} -> {out}")


if __name__ == "__main__":
    main()
