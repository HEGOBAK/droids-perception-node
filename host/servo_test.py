#!/usr/bin/env python3
"""Servo + IMU bench test analyzer.
  python3 host/servo_test.py                 # auto-find port, reset board, capture, analyze
  python3 host/servo_test.py --port /dev/cu.X --reset
  python3 host/servo_test.py --replay run.csv   # re-analyze a saved capture
Firmware: idf.py -B build_servo -DSERVO_TEST=1 build && flash (see firmware/main/exercises/servo_test).
Prints a short metric summary and PASS/FAIL per check; raw capture saved to host/servo_test_last.csv."""
import argparse, glob, sys, time
import numpy as np

def capture(port, reset, timeout=75):
    import serial
    s = serial.Serial(port, 115200, timeout=0.2)
    if reset:
        s.dtr = False; s.rts = True; time.sleep(0.1); s.rts = False  # EN pulse -> reboot
    rows, info, t_end, started = [], [], time.time() + timeout, False
    while time.time() < t_end:
        line = s.readline().decode(errors="ignore").strip()
        if line.startswith("SWT_INFO") or line.startswith("SWT_ERR"):
            info.append(line); print(line, flush=True)
        elif line == "SWT_START":
            started = True; print("SWT_START: servo is moving now", flush=True)
        elif line.startswith("SWT,"):
            rows.append(line)
        elif line.startswith("SWT_END"):
            break
    return rows, info

def parse(rows):
    a = np.array([[float(x) for x in r.split(",")[1:]] for r in rows if r.count(",") == 5])
    return a  # t_ms, cmd, yaw, gz, fails

def analyze(a):
    t, cmd, yaw, gz, fails = a.T
    t = t / 1000.0
    res = []
    def chk(name, ok, val): res.append((name, ok, val))
    dt = np.diff(t)
    chk("frames", len(t) > 1000, f"{len(t)} frames, dt mean {dt.mean()*1000:.1f} ms max {dt.max()*1000:.0f} ms")
    chk("imu read fails", fails[-1] == 0, f"{int(fails[-1])}")
    hold = t < 3.0
    chk("rest drift (first 3 s)", abs(yaw[hold][-1]) < 0.5, f"yaw {yaw[hold][-1]:+.2f} deg, gz mean {gz[hold].mean():+.3f} dps")
    # best lag (servo+IMU delay): shift commanded forward, fit yaw = g * cmd(t - lag)
    best = None
    for lag_ms in range(0, 400, 20):
        k = lag_ms // 20
        c = cmd[:len(cmd) - k] if k else cmd
        y = yaw[k:]
        g = float(np.dot(c, y) / np.dot(c, c))
        rms = float(np.sqrt(np.mean((y - g * c) ** 2)))
        if best is None or rms < best[0]: best = (rms, g, lag_ms)
    rms, g, lag = best
    chk("sign (yaw/cmd > 0)", g > 0, f"gain {g:+.3f}" + ("  <-- NEGATIVE: IMU z axis or servo direction flipped" if g < 0 else ""))
    chk("gain 0.85..1.15", 0.85 <= abs(g) <= 1.15, f"{abs(g):.3f} (1.0 = cmd deg == real deg)")
    chk("tracking rms < 4 deg", rms < 4.0, f"{rms:.2f} deg at best lag")
    chk("lag < 200 ms", lag < 200, f"{lag} ms")
    # settled step values (last 0.5 s of each hold)
    steps = {}
    for tgt in (20, -20, 40, -40):
        idx = np.where((np.abs(cmd - tgt) < 0.01) & (t < 12))[0]
        if len(idx): steps[tgt] = float(np.mean(yaw[idx[-20:]]))
    chk("step settle (yaw at +20/-20/+40/-40)", all(abs(v - k) < 0.15 * abs(k) + 2 for k, v in steps.items()),
        " ".join(f"{k:+d}->{v:+.1f}" for k, v in steps.items()))
    chk("returns to 0 at end", abs(yaw[-1]) < 3.0, f"final yaw {yaw[-1]:+.2f} deg")
    print("\n=== servo test summary ===")
    for n, ok, v in res: print(f"{'PASS' if ok else 'FAIL'}  {n}: {v}")
    print("OVERALL:", "PASS" if all(r[1] for r in res) else "FAIL")
    return all(r[1] for r in res)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port"); ap.add_argument("--reset", action="store_true", default=True)
    ap.add_argument("--replay"); ap.add_argument("--synth", action="store_true", help="self-test the analyzer")
    o = ap.parse_args()
    if o.synth:
        t = np.arange(0, 30, 0.02); cmd = np.where(t < 3, 0, 20 * np.sin(0.8 * (t - 3)))
        yaw = np.interp(t - 0.08, t, cmd) * 0.97 + np.random.randn(len(t)) * 0.2
        a = np.c_[t * 1000, cmd, yaw, np.gradient(yaw, t), np.zeros(len(t))]
        sys.exit(0 if analyze(a) is not None else 1)
    if o.replay:
        a = np.loadtxt(o.replay, delimiter=",")
    else:
        port = o.port or next(iter(sorted(glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/cu.usbserial*") + glob.glob("/dev/cu.wchusbserial*"))), None)
        if not port: sys.exit("no ESP32 serial port found (is USB_UART plugged in?)")
        print("port", port)
        rows, info = capture(port, o.reset)
        if not rows: sys.exit("no SWT data received; info: %s" % info)
        a = parse(rows)
        np.savetxt("host/servo_test_last.csv", a, delimiter=",", fmt="%.3f")
    sys.exit(0 if analyze(a) else 1)
