"""M11 trial session: runs a pre-registered protocol of paired trials, in a randomized but
reproducible order, in ONE window, logging each trial like target_screen.py does.

    python3 host/run_trials.py host/protocol_example.json -D 220            # run / resume the session
    python3 host/run_trials.py host/protocol_example.json --plan            # only print the order

Protocol file (JSON, or YAML if PyYAML is installed): controllers, paths with fixed parameters
and seeds, trial length, how many seconds the analysis discards, pilot blocks + main blocks,
and the master seed that fixes the order. See host/protocol_example.json.

ORDER: every block contains each (path, controller) pair exactly once, shuffled with a
random generator seeded by (master_seed, block number). The same protocol file always gives
the same order, so the order is pre-registered along with the protocol (its hash is in the manifest).

ONE TRIAL: send "MODE <controller>" → dot at 0° for rehome_s (the robot re-homes under the
new controller) → countdown_s with the dot at its start position → duration_s run → dot back
at 0° for rehome_s (still window for drift correction) → next trial.

FILES (in --out, default results/M11/):
    <block>-<path>-<controller>.csv   one per trial (P1 = pilot block 1, B01 = main block 1)
    manifest.json                     protocol + hash, the full plan, status of every trial
A trial is written to "<name>.csv.partial" and renamed only when it finished, so after a crash
just run the same command again: finished trials are skipped, a half-written one is set aside
(renamed *.crashed-<time>) and run again.

KEYS: P = pause after the current trial.  ESC = abort the current trial (it will be redone) and pause.
On the pause screen: SPACE continue, Q quit (resume later with the same command).
"""
import argparse
import hashlib
import json
import os
import sys
import time

import numpy as np

import serial_link as sl
import target_screen as ts

PATH_KEYS = {"bearing": "--bearing", "amp": "--amp", "freq": "--freq", "period": "--period",
             "max_rate": "--max-rate", "fmax": "--fmax", "seed": "--seed", "ramp": "--ramp"}


# ================================================================= protocol + plan

def load_protocol(path):
    with open(path) as f:
        text = f.read()
    if path.endswith((".yaml", ".yml")):
        import yaml                                     # pip install pyyaml (only for YAML files)
        p = yaml.safe_load(text)
    else:
        p = json.loads(text)
    check_protocol(p)
    return p


def check_protocol(p):
    for key in ["master_seed", "controllers", "paths", "duration_s", "blocks"]:
        if key not in p:
            raise SystemExit(f"protocol: missing {key!r}")
    names = [q["name"] for q in p["paths"]]
    if len(set(names)) != len(names):
        raise SystemExit("protocol: path names must be unique")
    for q in p["paths"]:
        unknown = set(q) - set(PATH_KEYS) - {"name", "path"}
        if unknown:
            raise SystemExit(f"protocol: path {q['name']}: unknown keys {sorted(unknown)}")
    p.setdefault("pilot_blocks", 0)
    p.setdefault("discard_s", 0)
    p.setdefault("rehome_s", 2.0)
    p.setdefault("countdown_s", 1.0)


def protocol_hash(p):
    """Fingerprint of the protocol (key order and spacing don't matter)."""
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]


def block_labels(p):
    pilots = [(f"P{k + 1}", True) for k in range(p["pilot_blocks"])]
    return pilots + [(f"B{k + 1:02d}", False) for k in range(p["blocks"])]


def plan_trials(p):
    """The full ordered list of trials. Pure function of the protocol → reproducible."""
    plan = []
    for b, (label, pilot) in enumerate(block_labels(p)):
        cells = [(q, c) for q in p["paths"] for c in p["controllers"]]
        rng = np.random.default_rng([p["master_seed"], b])
        for k in rng.permutation(len(cells)):
            q, c = cells[k]
            plan.append({"index": len(plan), "block": label, "pilot": pilot, "path": q["name"],
                         "mode": c, "file": f"{label}-{q['name']}-{c}.csv"})
    return plan


# ================================================================= manifest

def manifest_path(out):
    return os.path.join(out, "manifest.json")


def open_manifest(out, protocol, protocol_file):
    """Load the session manifest, or start one. Refuses a different protocol in the same folder."""
    os.makedirs(out, exist_ok=True)
    h = protocol_hash(protocol)
    if os.path.exists(manifest_path(out)):
        with open(manifest_path(out)) as f:
            m = json.load(f)
        if m["protocol_hash"] != h:
            raise SystemExit(f"{out} holds a session with another protocol (hash {m['protocol_hash']} ≠ {h}). "
                             "Use another --out folder.")
        return m
    return {"protocol_file": protocol_file, "protocol_hash": h, "protocol": protocol,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"), "plan": plan_trials(protocol), "trials": {}}


def save_manifest(out, m):
    tmp = manifest_path(out) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(m, f, indent=1)
    os.replace(tmp, manifest_path(out))                 # atomic: never a half-written manifest


def set_aside_partial(out, trial):
    """A .partial file = the program died during that trial. Keep it for inspection, redo the trial."""
    partial = os.path.join(out, trial["file"] + ".partial")
    if os.path.exists(partial):
        os.replace(partial, partial.replace(".partial", time.strftime(".crashed-%Y%m%d-%H%M%S")))
        return True
    return False


# ================================================================= one trial

def trial_argv(p, trial, s):
    """target_screen command-line arguments for this trial (so every default stays the same)."""
    q = next(q for q in p["paths"] if q["name"] == trial["path"])
    argv = ["-D", str(s.distance_mm), "--path", q["path"], "--duration", str(p["duration_s"]),
            "--countdown", str(p["countdown_s"]), "--rehome", str(p["rehome_s"]),
            "--hold", str(p["rehome_s"]), "--home-after", "--mode", p.get("aliases", {}).get(trial["mode"], trial["mode"]),
            "--port", s.port, "--parser", s.parser, "--size", s.size, "--fps", str(s.fps), "--dot-mm", str(s.dot_mm),
            "--out", os.path.join(s.out, trial["file"] + ".partial")]
    if getattr(s, "dot_level", None):
        argv += ["--dot-level", str(s.dot_level)]
    if getattr(s, "display", None) is not None:
        argv += ["--display", str(s.display)]
    # M11: protocol "send" = {"all": [...], "PID": [...], ...}: lines sent after MODE at the start of every trial (gains, deadband, ZERO)
    for line in p.get("send", {}).get("all", []) + p.get("send", {}).get(trial["mode"], []):
        argv += ["--send", line]
    for key, flag in PATH_KEYS.items():
        if key in q:
            argv += [flag, str(q[key])]
    for flag in ["no_serial", "dry_run", "windowed"]:
        if getattr(s, flag):
            argv.append("--" + flag.replace("_", "-"))
    return argv


def board_limped(path):
    """True if the trial log holds a 'LIMP ...' text line from the board (servo off until reboot)."""
    with open(path, errors="replace") as f:
        return any(",serial," in line and "LIMP " in line for line in f)


def valid_fraction(path):
    """Share of the run-phase telemetry samples whose target_valid is 1 (None if there are none)."""
    import csv as _csv
    n = ok = 0
    with open(path, newline="", errors="replace") as f:
        for row in _csv.reader(l for l in f if not l.startswith("#")):
            if len(row) > 6 and row[3] == "serial" and row[2] == "run" and row[6].startswith("{") and '"kind": "sample"' in row[6]:
                try:
                    n += 1; ok += bool(json.loads(row[6]).get("target_valid"))
                except ValueError:
                    n -= 1
    return None if n == 0 else ok / n


def raise_window():
    """Best effort: bring this process's window to the front (M12: another app once covered the dot)."""
    import subprocess
    try:
        subprocess.run(["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {os.getpid()}) to true'],
                       timeout=5, capture_output=True)
    except Exception:
        pass


def run_one(session, trial):
    """Run one trial in the shared window. Returns ('done' or 'aborted', the TargetApp)."""
    p, s = session.protocol, session.args
    args = ts.parse_args(trial_argv(p, trial, s))
    args.autostart = True
    args.extra_meta = {"trial": trial, "protocol_hash": session.manifest["protocol_hash"],
                       "protocol_name": p.get("name"), "discard_s": p["discard_s"]}
    app = ts.TargetApp(args, session.pg, session.screen, session.vsync_ok, session.cal)
    app.reader = session.reader
    if app.reader:
        app.reader.display = app.display
    finished = app.loop()
    if app.reader:
        app.reader.log = None                           # detach before closing the file
    app.log.close()
    session.pause = session.pause or app.pause_requested
    if finished and board_limped(args.out):             # M11: the firmware cut the servo (LIMP): the trial is not a valid run
        os.replace(args.out, args.out.replace(".partial", time.strftime(".limp-%Y%m%d-%H%M%S")))
        return "limp", app
    if finished:
        vf = valid_fraction(args.out)
        if vf is not None and vf < 0.90:                 # M12 guard: the target was not seen (screen covered?): not a valid run, retried later with the same seed
            print(f"GUARD: {trial['file']} had only {100 * vf:.0f}% valid target frames: set aside, waiting for the dot to be visible", flush=True)
            os.replace(args.out, args.out.replace(".partial", time.strftime(".invalid-%Y%m%d-%H%M%S")))
            return "invalid", app
        os.replace(args.out, args.out[:-len(".partial")])
        return "done", app
    os.replace(args.out, args.out.replace(".partial", time.strftime(".aborted-%Y%m%d-%H%M%S")))
    return "aborted", app


# ================================================================= session

class Session:
    def __init__(self, protocol, protocol_file, args):
        self.protocol, self.args = protocol, args
        self.manifest = open_manifest(args.out, protocol, protocol_file)
        self.pause = not (args.dry_run or args.autostart)   # wait for SPACE before the first trial
        self.reader = None

    def todo(self):
        """Trials whose .csv does not exist yet, in plan order."""
        return [t for t in self.manifest["plan"]
                if not os.path.exists(os.path.join(self.args.out, t["file"]))]

    def open(self):
        self.pg, self.screen, self.vsync_ok = ts.open_display(self.args)
        self.cal = ts.setup_calibration(self.args)
        if not self.args.no_serial:
            ser = sl.open_serial(self.args.port, 115200)
            self.reader = sl.SerialReader(ser, None, sl.DisplayState(), sl.load_parser(self.args.parser))
            self.reader.start()
            time.sleep(self.args.boot_wait)             # opening the port resets the board: IMU calibration takes ~10 s

    def record(self, trial, status, app):
        entry = self.manifest["trials"].setdefault(trial["file"], {"attempts": 0})
        entry["attempts"] += 1
        entry.update(status=status, finished=time.strftime("%Y-%m-%d %H:%M:%S"),
                     rows=app.log.rows, fps=round(app.stats.summary().get("fps", float("nan")), 2))
        save_manifest(self.args.out, self.manifest)

    def run(self, stop_after=None):
        save_manifest(self.args.out, self.manifest)
        done_now = 0
        while True:
            todo = self.todo()
            if not todo or (stop_after is not None and done_now >= stop_after):
                return len(todo)
            if self.pause and not self.pause_screen(todo):
                return len(todo)
            trial = todo[0]
            if set_aside_partial(self.args.out, trial):
                print(f"set aside a half-written {trial['file']} (crash?), running it again")
            print(f"[{trial['index'] + 1}/{len(self.manifest['plan'])}] {trial['file']}")
            status, app = run_one(self, trial)
            self.record(trial, status, app)
            if status == "limp":                         # runaway: stop the session, a person looks (the board needs a reboot anyway)
                print(f"LIMP in {trial['file']}: session stopped, servo is off until the board is rebooted")
                return len(self.todo())
            if status == "invalid":                      # M12 guard: park (the dot sits at 0 deg, the robot is idle), raise the window, wait, retry the same trial
                self.invalid_streak = getattr(self, "invalid_streak", 0) + 1
                if self.invalid_streak > self.args.max_invalid:
                    print(f"GUARD: {self.args.max_invalid + 1} invalid trials in a row, giving up", flush=True)
                    return len(self.todo())
                for _ in range(30):
                    raise_window()
                    self.draw_idle(["TARGET NOT SEEN - waiting (do not cover this window)"])
                    for event in self.pg.event.get():
                        pass
                    time.sleep(1.0)
                continue
            self.invalid_streak = 0
            if status == "aborted":
                self.pause = True
            else:
                done_now += 1

    def pause_screen(self, todo):
        """Waits for SPACE (True) or Q (False). The dot sits at 0° so the robot stays calm."""
        pg, t = self.pg, todo[0]
        lines = [f"PAUSED. {len(todo)} trials left, next: {t['file']}",
                 "SPACE continue   Q quit (run the same command later to resume)"]
        while True:
            for event in pg.event.get():
                if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key in (pg.K_q, pg.K_ESCAPE)):
                    return False
                if event.type == pg.KEYDOWN and event.key == pg.K_SPACE:
                    self.pause = False
                    return True
            self.draw_idle(lines)
            time.sleep(0.03)

    def draw_idle(self, lines):
        self.screen.fill(ts.BACKGROUND)
        w, h = self.screen.get_size()
        cal = self.cal
        radius = self.args.dot_mm / 2 * cal["px_per_mm"]
        y = cal["dot_y"] if cal["dot_y"] is not None else h // 2
        self.pg.draw.circle(self.screen, ts.DOT_COLOR, (w / 2 + cal["center_offset_px"], y), radius)
        ts.draw_text(self.pg, self.screen, lines)
        self.pg.display.flip()

    def close(self):
        if self.reader:
            self.reader.stop()
        self.pg.quit()


# ================================================================= command line

def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("protocol")
    p.add_argument("-D", "--distance-mm", type=float, help="servo shaft → screen, mm")
    p.add_argument("--out", default=os.path.join("results", "M11"))
    p.add_argument("--plan", action="store_true", help="print the trial order and exit")
    p.add_argument("--port", default="/dev/cu.usbmodem1201")
    p.add_argument("--parser", choices=["auto", "text", "telemetry"], default="auto")
    p.add_argument("--no-serial", action="store_true")
    p.add_argument("--max-invalid", type=int, default=40, help="give up the session after this many invalid (<90 %% valid frames) trials in a row (default 40, the M12 behaviour; gate 10 uses 1 = one rerun)")
    p.add_argument("--autostart", action="store_true", help="don't wait for SPACE before the first trial")
    p.add_argument("--dry-run", action="store_true", help="headless (tests)")
    p.add_argument("--windowed", action="store_true")
    p.add_argument("--size", default="1470x956")
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--dot-mm", type=float, default=30.0)
    p.add_argument("--px-per-mm", type=float)
    p.add_argument("--boot-wait", type=float, default=0.0, help="s to wait after opening the serial port (it resets the board; 22 on the rig)")
    p.add_argument("--dot-level", type=float, help="dot brightness 0.2..1 (rig: 0.5)")
    p.add_argument("--display", type=int, help="pygame display index of the MacBook panel the rig faces")
    p.add_argument("--stop-after", type=int, help="stop after N finished trials (testing)")
    return p.parse_args(argv)


def print_plan(plan):
    for t in plan:
        print(f"{t['index'] + 1:3d}  {t['block']:<4} {'pilot' if t['pilot'] else '':<6}{t['path']:<10} {t['mode']}")


def main(argv=None):
    args = parse_args(argv)
    protocol = load_protocol(args.protocol)
    if args.plan:
        print_plan(plan_trials(protocol))
        print(f"protocol hash {protocol_hash(protocol)}")
        return 0
    if args.dry_run:
        args.distance_mm = args.distance_mm or 220.0
    if not args.distance_mm:
        sys.exit("need -D/--distance-mm (servo shaft → screen, mm)")
    session = Session(protocol, args.protocol, args)
    session.open()
    try:
        left = session.run(args.stop_after)
    finally:
        session.close()
    print(f"{left} trials left" if left else "session complete")
    return left


if __name__ == "__main__":
    main()
