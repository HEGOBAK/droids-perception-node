"""DEMO video run (docs/M16/LOG.md, demo entry): NOT an experiment, no statistics. Plays four controller stages x three clips
(still / sine30 / rand4, gate-11 path definitions) in a FIXED order with an on-screen label, so a phone can film the rig and the
dot in one shot. Reuses run_trials.py (same trial machinery, logging, LIMP and valid-frame guards). Writes logs to --out only.

    .venv/bin/python host/demo_run.py docs/protocol_demo.json -D 341 --out results/demo/rehearsal --preroll 5 --port ... --boot-wait 16 --dot-level 0.5 --autostart

Label: top-left, light grey (never red), well above the dot row. Extra guard: a finished clip whose peak |pan| > 20 deg stops the run
(file renamed .overlimit); the firmware's own 20 deg stop / 22 deg LIMP stay as they are.
"""
import csv
import json
import os
import sys
import time

import run_trials as rt
import target_screen as ts

LABELS = {"PI_NODB": "1  PI, deadband OFF  (before the jiggle fix)",
          "PI_DB": "2  PI + deadband 0.5 deg  (jiggle fix ON, tuned)",
          "PRED_S": "3  PI + predictor (retuned classic, FILT 3)",
          "PRED_L": "4  PI + network predictor (FILT 4)",
          "JIG_OFF": "Same controller (PI): jiggle fix OFF  (deadband 0)",
          "JIG_ON": "Same controller (PI): jiggle fix ON  (deadband 0.5 deg)"}
PATHS = {"still4": "still dot, -5 deg", "sine30": "moving dot: sine 9 deg, 0.3 Hz", "rand4": "moving dot: random path (seed 302)"}
LABEL_COLOR = (205, 205, 205)
PAN_STOP = 20.0


class LabelApp(ts.TargetApp):
    def draw(self, bearing, x):
        super().draw(bearing, x)
        trial = self.args.extra_meta["trial"]
        if self.phase == "run":
            tline = f"t = {self.phase_t:5.1f} s"
        else:
            tline = {"rehome": "re-homing", "countdown": "get ready", "done": "hold"}.get(self.phase, "")
        draw_label(self.pg, self.screen, [LABELS[trial["mode"]], PATHS[trial["path"]], tline])


def draw_label(pg, screen, lines):
    font = pg.font.Font(None, 46)
    y = 110
    for text in lines:
        screen.blit(font.render(text, True, LABEL_COLOR), (40, y))
        y += 48


def peak_pan(path):
    peak = 0.0
    with open(path, newline="", errors="replace") as f:
        for row in csv.reader(l for l in f if not l.startswith("#")):
            if len(row) > 6 and row[3] == "serial" and row[6].startswith("{") and '"kind": "sample"' in row[6]:
                try:
                    peak = max(peak, abs(float(json.loads(row[6])["pan"])))
                except (ValueError, KeyError):
                    pass
    return peak


def make_plan(p):
    plan = []
    for c in p["controllers"]:
        for q in p["paths"]:
            plan.append({"index": len(plan), "block": "D01", "pilot": False, "path": q["name"], "mode": c,
                         "file": f"D01-{q['name']}-{c}.csv"})
    return plan


CUE = (235, 235, 235)
GREEN = (140, 255, 140)


def draw_scene(session, cues, color=CUE, size=96, label=None):
    """Dot parked at 0 deg (same row as the clips), big non-red cue text in the empty band between the label and the dot."""
    pg, screen, cal = session.pg, session.screen, session.cal
    screen.fill(ts.BACKGROUND)
    w, h = screen.get_size()
    lvl = max(0.2, min(1.0, session.args.dot_level or 1.0))
    y = cal["dot_y"] if cal["dot_y"] is not None else h // 2
    pg.draw.circle(screen, (int(255 * lvl), 0, 0), (w / 2 + cal["center_offset_px"], y), session.args.dot_mm / 2 * cal["px_per_mm"])
    if label:
        draw_label(pg, screen, label)
    font = pg.font.Font(None, size)
    yy = 290
    for text in cues:
        screen.blit(font.render(text, True, color), (40, yy))
        yy += int(size * 0.9)
    pg.display.flip()


def wait_key(session, cues_fn, keys, label=None, color=CUE, size=96):
    """Show cues until one of `keys` (pygame key names, e.g. 'space', 'r') is pressed; Q/ESC returns None."""
    pg = session.pg
    while True:
        for event in pg.event.get():
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key in (pg.K_q, pg.K_ESCAPE)):
                return None
            if event.type == pg.KEYDOWN:
                name = pg.key.name(event.key)
                if name in keys:
                    return name
        draw_scene(session, cues_fn(), color, size, label)
        time.sleep(0.03)


def timed(session, seconds, cues_fn, color=CUE, size=96, label=None):
    pg = session.pg
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < seconds:
        for event in pg.event.get():
            if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key in (pg.K_q, pg.K_ESCAPE)):
                return False
        draw_scene(session, cues_fn(seconds - (time.perf_counter() - t0)), color, size, label)
        time.sleep(0.03)
    return True


def tlog(args, msg):
    os.makedirs("results/demo", exist_ok=True)
    with open(os.path.join("results", "demo", "takes.log"), "a") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def main():
    argv = sys.argv[1:]
    countdown = 10.0
    if "--cue-countdown" in argv:
        i = argv.index("--cue-countdown"); countdown = float(argv[i + 1]); del argv[i:i + 2]
    one_part = "--one-part" in argv
    if one_part:
        argv.remove("--one-part")
    parts_only = None
    if "--parts" in argv:
        i = argv.index("--parts"); parts_only = [int(x) for x in argv[i + 1].split(",")]; del argv[i:i + 2]
    args = rt.parse_args(argv)
    protocol = rt.load_protocol(args.protocol)
    if not args.distance_mm:
        sys.exit("need -D")
    boot_wait, args.boot_wait = args.boot_wait, 0.0            # the board start-up is waited out below with a message on screen
    session = rt.Session(protocol, args.protocol, args)
    base_out = args.out
    ts.TargetApp = LabelApp                                   # run_trials builds ts.TargetApp per trial
    orig_run_one = rt.run_one

    def run_one(sess, trial):
        status, app = orig_run_one(sess, trial)
        f = os.path.join(session.args.out, trial["file"])
        if status == "done":
            pk = peak_pan(f)
            print(f"  {trial['file']}: peak |pan| {pk:.1f} deg", flush=True)
            if pk > PAN_STOP:
                os.replace(f, f + time.strftime(".overlimit-%Y%m%d-%H%M%S"))
                print("PAN GUARD: peak > 20 deg, run stopped", flush=True)
                return "limp", app
        return status, app
    rt.run_one = run_one
    session.open()
    plan_all = make_plan(protocol)
    ctrls = protocol["controllers"]
    quit_ = False
    try:
        if args.no_serial is False and boot_wait:
            ok = timed(session, boot_wait, lambda left: ["Board starting: %d s" % int(left + 0.999), "(wait, do not record yet)"])
            if not ok:
                return 1
        groups = [list(ctrls)] if one_part else [[c] for c in ctrls]
        for n, grp in enumerate(groups, 1):
            c = grp[0]
            if parts_only and n not in parts_only:
                continue
            plan = [dict(t, index=k) for k, t in enumerate(t for t in plan_all if t["mode"] in grp)]
            take = 0
            while True:
                take += 1
                key = wait_key(session, lambda: [f"PART {n} of {len(groups)}: press SPACE when ready", "", "Controller: " + (LABELS[c][3:].strip() if not one_part else "close-up, still dot, jiggle fix off then on")], {"space"}, size=70)
                if key is None:
                    quit_ = True
                    break
                ok = timed(session, countdown, lambda left: ["START RECORDING", "in %d s" % int(left + 0.999)], color=GREEN)
                if not ok:
                    quit_ = True
                    break
                args.out = os.path.join(base_out, f"part{n}_take{take}")
                os.makedirs(args.out, exist_ok=True)
                session.manifest = {"protocol_file": args.protocol, "protocol_hash": rt.protocol_hash(protocol), "protocol": protocol,
                                    "created": time.strftime("%Y-%m-%d %H:%M:%S"), "plan": plan, "trials": {}}
                session.invalid_streak = 0
                session.pause = False
                tlog(args, f"part {n} take {take} START {c} -> {args.out}")
                left = session.run()
                tlog(args, f"part {n} take {take} END left={left}")
                if left:
                    msg = ["STOP RECORDING", "", f"Part {n} take {take} FAILED (see log)", "press R to redo this part"]
                    key = wait_key(session, lambda: msg, {"r"}, color=GREEN)
                    if key is None:
                        quit_ = True
                        break
                    tlog(args, f"part {n} take {take} redo (failed take)")
                    continue
                last = n == len(groups)
                cues = ["STOP RECORDING", "", "SPACE: " + ("finish" if last else "next part") + "     R: redo this part"]
                key = wait_key(session, lambda: cues, {"space", "r"}, color=GREEN)
                if key is None:
                    quit_ = True
                    break
                if key == "r":
                    tlog(args, f"part {n} take {take} redo (Chu pressed R)")
                    continue
                tlog(args, f"part {n} take {take} accepted")
                break
            if quit_:
                break
        if not quit_:
            timed(session, 2.0, lambda left: ["ALL PARTS DONE"], color=GREEN)
    finally:
        session.close()
    print("demo run stopped by key" if quit_ else "demo run complete")
    return 1 if quit_ else 0


if __name__ == "__main__":
    sys.exit(main())
