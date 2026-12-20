"""M8: record the measurement logs by running target_screen.py once per test (rig must be set up as in M6 C3).

    python3 host/m8_record.py -D 400 --out results/M8 [--only latency scale ...] [--dry] [--port ...]

Test        ESP32 command            dot (target_screen.py)                            seconds
latency     TEST HOLD 0              step +-5 deg every 1.5 s +-0.3 s, --sync 40          ~70
scale       TEST HOLD 0              sine +-20 deg 0.2 Hz, --sync 40                       ~70
still       TEST HOLD 0              still at 0 deg                                        ~66
step15      TEST STEP 15            still                                                 ~35
step5       TEST STEP 5              still                                                 ~35
rev         TEST REV (800 ms x 5)    still                                                 ~270
poke        TEST HOLD 0              still; PUSH the turntable by hand (see below)         ~45

Poke: gently push left, let go, wait 1 s (do not hold it displaced); then right; at least 6 times each.
Then:  python3 host/analyze_m8.py results/M8/*.csv
Keep the rig and the screen untouched for the first six. Press SPACE in the target window for each test.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REV_DWELL_MS, REV_CYCLES = 800, 5
REV_SECONDS = 2.5 + REV_CYCLES * 64 * REV_DWELL_MS / 1000.0          # prepos + settle + stairs


def plan(a):
    sync = ["--sync", "40", "--countdown", "3", "--hold", "2"]
    plain = ["--countdown", "3", "--hold", "1.5"]
    return {
        "latency": ["--send", "ZERO", "--send", "TEST HOLD 0", "--path", "step", "--amp", "5", "--period", "1.5", "--jitter", "0.3",
                    "--duration", "60", "--label", "latency"] + sync,
        "scale": ["--send", "ZERO", "--send", "TEST HOLD 0", "--path", "sine", "--amp", "20", "--freq", "0.2",
                  "--duration", "60", "--label", "scale"] + sync,
        "still": ["--send", "ZERO", "--send", "TEST HOLD 0", "--path", "still", "--bearing", "0", "--duration", "60",
                  "--label", "still"] + plain,
        "step15": ["--send", "ZERO", "--send", "TEST STEP 15", "--path", "still", "--duration", "30", "--label", "step15"] + plain,
        "step5": ["--send", "ZERO", "--send", "TEST STEP 5", "--path", "still", "--duration", "30", "--label", "step5"] + plain,
        "rev": ["--send", f"TEST REV {REV_DWELL_MS} {REV_CYCLES}", "--path", "still",
                "--duration", str(int(REV_SECONDS + 4)), "--label", "rev"] + plain,
        "poke": ["--send", "ZERO", "--send", "TEST HOLD 0", "--path", "still", "--duration", "45", "--label", "poke"] + plain,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-D", "--distance-mm", type=float, required=True)
    ap.add_argument("--out", default=os.path.join("results", "M8"))
    ap.add_argument("--port", default="/dev/cu.usbmodem5B414838131")
    ap.add_argument("--only", nargs="+", choices=list(plan(None)))
    ap.add_argument("--dry", action="store_true", help="print the commands, run nothing")
    a = ap.parse_args(argv)
    cmds = plan(a)
    for name in (a.only or list(cmds)):
        cmd = [sys.executable, os.path.join(HERE, "target_screen.py"), "-D", str(a.distance_mm), "--out", a.out,
               "--port", a.port, "--parser", "telemetry", "--autostart", "--boot-wait", "16"] + cmds[name]
        print(f"[{name}] " + " ".join(f"'{c}'" if " " in c else c for c in cmd))
        if a.dry:
            continue
        rc = subprocess.call(cmd)
        if rc != 0:
            sys.exit(f"{name}: target_screen.py exited with {rc}")
    return 0


if __name__ == "__main__":
    main()
