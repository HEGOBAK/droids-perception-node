"""host/link_test.py: measure the M7 link. Usage: python3 host/link_test.py PORT [--duration 120] [--reset] [--cmd "MODE PID"]..."""
import argparse
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import serial  # noqa: E402
import telemetry  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--duration", type=float, default=120)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--reset", action="store_true", help="pulse RTS to reboot the board first (catches boot text)")
    ap.add_argument("--cmd", action="append", default=[], help="line to send after 3 s (repeatable)")
    a = ap.parse_args()

    ser = serial.Serial(a.port, a.baud, timeout=0.05)
    if a.reset:
        ser.dtr = False
        ser.rts = True
        time.sleep(0.1)
        ser.rts = False
    p = telemetry.Parser()
    tus, texts = [], []
    t0 = time.monotonic()
    sent = False
    while time.monotonic() - t0 < a.duration:
        if a.cmd and not sent and time.monotonic() - t0 > 3:
            for c in a.cmd:
                ser.write((c + "\n").encode())
                time.sleep(0.2)
            sent = True
        for item in p.feed(ser.read(4096)):
            if isinstance(item, dict):
                tus.append(item["time_s"])
            else:
                texts.append(item)
    el = time.monotonic() - t0
    gaps = [(b - a_) * 1000 for a_, b in zip(tus, tus[1:]) if b > a_]
    gaps_sorted = sorted(gaps)
    n = p.stats["frames"]
    dropped_pct = 100.0 * p.stats["dropped"] / max(1, n + p.stats["dropped"])
    print("stats:", p.stats)
    print(f"frames {n} in {el:.1f}s = {n / el:.2f} fps, dropped {dropped_pct:.3f}%")
    if gaps:
        print(f"board tick gap ms (t_us): median {statistics.median(gaps):.1f}  p99 {gaps_sorted[int(0.99 * (len(gaps_sorted) - 1))]:.1f}  max {max(gaps):.1f}")
    print("text lines:", [t for t in texts if not t.startswith("TIMING")][:20])
    ok = (abs(n / el - 50) < 1.0 and p.stats["crc_errors"] == 0 and dropped_pct < 0.1 and p.stats["reboots"] == 0)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
