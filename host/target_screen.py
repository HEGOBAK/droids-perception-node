"""Target screen: draws the red dot the robot tracks, and logs everything for analysis (M6).

The laptop screen replaces a second robot: we KNOW where the dot is, so we know the true
bearing of the target at every moment (ground truth), with no extra hardware.

Typical use (from the repo root, see host/README-host.md for the full recipe):
    python3 host/target_screen.py --calibrate                      # once per screen
    python3 host/target_screen.py -D 220 --path sine --amp 20 --freq 0.2 --duration 30 --mode PID

Keys before the trial:  SPACE start   ↑/↓ dot row   ←/→ shift the 0° point   S save row+shift   Q/ESC quit
During the trial:       ESC abort (the log is kept)

Files: geometry + paths in target_paths.py, serial reader + CSV log in serial_link.py.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

import target_paths as tp
import serial_link as sl

BACKGROUND = (40, 40, 40)          # dark grey: the dot is the only red thing on the screen
DOT_COLOR = (255, 0, 0)
TEXT_COLOR = (150, 150, 150)       # grey text, never red (red text would confuse the robot)
BAR_COLOR = (230, 230, 230)


# ================================================================= command line

def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-D", "--distance-mm", type=float, help="servo shaft (pan axis) → screen glass, mm")
    p.add_argument("--path", choices=["still", "sine", "step", "random", "triangle", "holdmove"], default="still")
    p.add_argument("--bearing", type=float, default=0.0, help="still bearing / centre of the other paths, deg (+ = left)")
    p.add_argument("--amp", type=float, default=15.0, help="sine/step/random amplitude, deg")
    p.add_argument("--freq", type=float, default=0.2, help="sine frequency, Hz")
    p.add_argument("--ramp", type=float, default=0.0, help="M11b: still/sine excursion grows with a smoothstep over RAMP s from the run start (0 = off)")
    p.add_argument("--period", type=float, default=2.0, help="step: seconds between jumps")
    p.add_argument("--jitter", type=float, default=0.0, help="step: each hold lasts period ± U(0, JITTER) s (M8 latency)")
    p.add_argument("--sync", type=int, default=0, metavar="N",
                   help="M8: send N 'PING n' lines during the countdown and N more after the run (clock offset)")
    p.add_argument("--max-rate", type=float, default=60.0, help="random: max speed, deg/s")
    p.add_argument("--fmax", type=float, default=0.5, help="random: highest frequency, Hz")
    p.add_argument("--seed", type=int, help="random: seed (default: a new one, written to the log)")
    p.add_argument("--duration", type=float, default=30.0, help="trial length, s")
    p.add_argument("--countdown", type=float, default=3.0, help="dot shown at its start position this long first, s")
    p.add_argument("--hold", type=float, default=1.5, help="keep logging this long after the trial, s")
    p.add_argument("--rehome", type=float, default=0.0, help="before the countdown: dot at 0° this long, s")
    p.add_argument("--home-after", action="store_true", help="during the hold: dot back at 0°")
    p.add_argument("--dot-mm", type=float, default=30.0, help="dot diameter on the glass, mm")
    p.add_argument("--bearing-sign", type=int, choices=[1, -1], default=1, help="-1 mirrors left/right")
    p.add_argument("--mode", help='send "MODE <x>" to the ESP32 before the trial, e.g. PID, PRED or RL')
    p.add_argument("--send", action="append", default=[], metavar="LINE",
                   help='extra line sent at SPACE after MODE (repeatable), e.g. --send "TEST HOLD 0"')
    p.add_argument("--label", default="", help="extra word in the log file name")
    p.add_argument("--out", default=os.path.join("results", "M6"), help="log folder, or a .csv file name")
    p.add_argument("--port", default="/dev/cu.usbmodem1201")
    p.add_argument("--baud", type=int, default=115200, help="ignored by USB CDC, kept for UART adapters")
    p.add_argument("--parser", choices=["auto", "text", "telemetry"], default="auto")
    p.add_argument("--no-serial", action="store_true", help="display only, no ESP32")
    p.add_argument("--boot-wait", type=float, default=0.0,
                   help="after opening the port wait this long (s) for the board to reboot (opening resets it)")
    p.add_argument("--autostart", action="store_true", help="don't wait for SPACE")
    p.add_argument("--calibrate", action="store_true", help="measure px_per_mm with a ruler")
    p.add_argument("--screen-width-mm", type=float, help="calibrate from the visible screen width instead")
    p.add_argument("--px-per-mm", type=float, help="override the calibration file for this run")
    p.add_argument("--dry-run", action="store_true", help="headless test: dummy video, window, autostart")
    p.add_argument("--size", default="1470x956", help="window size for --dry-run / --windowed")
    p.add_argument("--display", type=int, help="pygame display index; default: the display whose size matches screen_cal.json (the MacBook panel the rig faces), else 0")
    p.add_argument("--dot-level", type=float, default=1.0, help="dot brightness 0.2..1 (red channel / 255). Lower it when the camera washes the dot out to pink (saturation < 0.5 = not red)")
    p.add_argument("--windowed", action="store_true", help="window instead of full screen (debugging)")
    p.add_argument("--fps", type=int, default=60, help="frame cap when vsync is not available")
    return p.parse_args(argv)


# ================================================================= display

def open_display(args):
    """Full screen with vsync if possible. Returns (pygame, screen, vsync_ok)."""
    if args.dry_run:
        os.environ["SDL_VIDEODRIVER"] = "dummy"          # no window at all
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    pygame.display.init()                               # only what we need (no sound → no audio warnings)
    pygame.font.init()
    display_idx = 0
    if args.dry_run or args.windowed:
        size, flags = tuple(int(v) for v in args.size.split("x")), 0
    else:
        # desktop size is in macOS "points" (not Retina pixels): ALL drawing below uses these units,
        # so px_per_mm must be measured in them too (calibration mode does exactly that).
        sizes = pygame.display.get_desktop_sizes()
        idx = args.display
        if idx is None:                                  # several monitors: pick the one the calibration was made on
            try:
                cal = tuple(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "screen_cal.json")))["screen_size"])
            except Exception:
                cal = None
            idx = next((i for i, sz in enumerate(sizes) if tuple(sz) == cal), 0)
        size, flags = sizes[idx], pygame.FULLSCREEN
        display_idx = idx
    try:
        if args.dry_run:
            raise pygame.error("dummy video driver has no vsync")
        screen = pygame.display.set_mode(size, flags | pygame.SCALED, vsync=1, display=display_idx)
        vsync_ok = True
    except pygame.error:
        screen = pygame.display.set_mode(size, flags, display=display_idx)
        vsync_ok = False
    pygame.display.set_caption("target_screen")
    pygame.mouse.set_visible(False)
    return pygame, screen, vsync_ok


def draw_text(pygame, screen, lines, y=20):
    font = pygame.font.Font(None, 28)
    for text in lines:
        screen.blit(font.render(text, True, TEXT_COLOR), (20, y))
        y += 28


# ================================================================= calibration mode

def calibration_help(cal, typed, width):
    return ["CALIBRATION   (all numbers are in draw units, the same units the dot is drawn in)",
            f"screen {width} units wide, px_per_mm = {cal['px_per_mm']:.4f}",
            "1. Hold a ruler on the glass. The white bar SHOULD be 100 mm long.",
            "2. Type the length you measure in mm (e.g. 97.5) and press ENTER: the bar is redrawn.",
            "   Or fine-tune with ←/→ (0.1 %) and ↑/↓ (1 %) until the ruler reads 100 mm.",
            "3. When it is exactly 100 mm: press S to save to host/screen_cal.json.  Q/ESC quits.",
            f"measured: {typed}_"]


def draw_calibration(pygame, screen, cal, typed):
    w, h = screen.get_size()
    screen.fill(BACKGROUND)
    bar = 100 * cal["px_per_mm"]
    x0, y = (w - bar) / 2, h / 2
    pygame.draw.rect(screen, BAR_COLOR, (x0, y - 3, bar, 6))
    for mm in range(0, 101, 10):                        # ticks every 10 mm
        x = x0 + mm * cal["px_per_mm"]
        tick = 24 if mm in (0, 50, 100) else 12
        pygame.draw.line(screen, BAR_COLOR, (x, y - tick), (x, y + tick), 2)
    draw_text(pygame, screen, calibration_help(cal, typed, w))
    pygame.display.flip()


def calibration_key(event, pygame, cal, typed):
    """Handle one key. Returns (typed, action) with action in None / 'save' / 'quit'."""
    k = event.key
    factor = {pygame.K_RIGHT: 1.001, pygame.K_LEFT: 1 / 1.001, pygame.K_UP: 1.01, pygame.K_DOWN: 1 / 1.01}
    if k in factor:
        cal["px_per_mm"] *= factor[k]
    elif k in (pygame.K_RETURN, pygame.K_KP_ENTER) and typed:
        measured = float(typed)                         # bar was 100*px_per_mm units long, measured mm
        cal["px_per_mm"] = 100 * cal["px_per_mm"] / measured
        typed = ""
    elif k == pygame.K_BACKSPACE:
        typed = typed[:-1]
    elif event.unicode and event.unicode in "0123456789.":
        typed += event.unicode
    elif k == pygame.K_s:
        return typed, "save"
    elif k in (pygame.K_q, pygame.K_ESCAPE):
        return typed, "quit"
    return typed, None


def run_calibration(pygame, screen, cal):
    typed = ""
    while True:
        draw_calibration(pygame, screen, cal, typed)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                typed, action = calibration_key(event, pygame, cal, typed)
                if action:
                    return action == "save"
        time.sleep(0.02)


def save_cal(cal, screen):
    cal["screen_size"] = list(screen.get_size())
    cal["measured"] = True
    path = tp.save_calibration(cal)
    print(f"saved px_per_mm = {cal['px_per_mm']:.4f} (screen {cal['screen_size']} units) → {path}")


# ================================================================= frame timing

class FrameStats:
    """Remembers flip times and how long the drawing took, to check we really get 60 fps."""

    def __init__(self):
        self.flips, self.work = [], []

    def add(self, t_flip, work_s):
        self.flips.append(t_flip)
        self.work.append(work_s)

    def summary(self, nominal_fps=60):
        if len(self.flips) < 3:
            return {}
        dt = np.diff(self.flips) * 1000
        work = np.array(self.work) * 1000
        return {"frames": len(self.flips), "fps": 1000 / dt.mean(), "dt_mean_ms": dt.mean(),
                "dt_p95_ms": np.percentile(dt, 95), "dt_max_ms": dt.max(),
                "missed": int(np.sum(dt > 1.5 * 1000 / nominal_fps)),
                "work_mean_ms": work.mean(), "work_max_ms": work.max()}

    def report(self, nominal_fps=60):
        s = self.summary(nominal_fps)
        if not s:
            return "frame timing: too few frames"
        return (f"frame timing: {s['frames']} frames, {s['fps']:.2f} fps, dt mean {s['dt_mean_ms']:.2f} ms "
                f"p95 {s['dt_p95_ms']:.2f} max {s['dt_max_ms']:.2f}, missed {s['missed']}, "
                f"draw work mean {s['work_mean_ms']:.3f} ms max {s['work_max_ms']:.3f} ms")


# ================================================================= clock sync (M8)

class PingSender:
    """--sync N: 'PING n' every PING_GAP_S during the countdown (n = 0..N-1) and again after the run
    (n = 1000..1000+N-1). The ESP32 answers 'PONG n t_esp_us' at once; m8_sync.py turns the pairs into the
    host <-> esp_timer clock offset (start and end give the drift). Needs --countdown and --hold >= N * 0.03 s."""

    PING_GAP_S = 0.03
    END_BASE = 1000

    def __init__(self, count):
        self.count = count
        self.sent = {"countdown": 0, "done": 0}
        self.last = 0.0

    def tick(self, now, phase, reader):
        k = self.sent[phase]
        if k >= self.count or now - self.last < self.PING_GAP_S:
            return
        reader.send_line(f"PING {k + (self.END_BASE if phase == 'done' else 0)}")
        self.sent[phase] = k + 1
        self.last = now


# ================================================================= the trial

class TargetApp:
    """Setup → countdown → run → done. One frame per loop; the bearing is computed from the clock."""

    def __init__(self, args, pygame, screen, vsync_ok, cal):
        self.args, self.pg, self.screen, self.vsync_ok, self.cal = args, pygame, screen, vsync_ok, cal
        self.w, self.h = screen.get_size()
        if cal["dot_y"] is None:
            cal["dot_y"] = self.h // 2
        self.display = sl.DisplayState()
        self.stats = FrameStats()
        self.clock = pygame.time.Clock()
        self.log, self.reader = None, None
        self.pause_requested = False
        self.phase, self.t_start = "setup", None         # t_start = host time when the run begins
        self.pings = PingSender(args.sync)
        self.rebuild()

    def rebuild(self):
        """(Re)compute geometry and path, e.g. after the 0° point moved."""
        a, cal = self.args, self.cal
        self.geom = tp.Geometry(self.w, cal["px_per_mm"], a.distance_mm, cal["center_offset_px"],
                                a.dot_mm, a.bearing_sign)
        self.path, self.warnings = tp.make_path(a.path, self.geom.max_bearing(), a.bearing, a.amp,
                                                a.freq, a.period, a.max_rate, a.seed, a.fmax, a.jitter, a.ramp)
        if a.path == "random":
            a.seed = self.path.params["seed"]            # keep the same seed when rebuilding

    def meta(self):
        a = self.args
        return {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "path": self.path.params,
                "distance_mm": a.distance_mm, "px_per_mm": self.cal["px_per_mm"],
                "px_per_mm_measured": self.cal["measured"], "screen_size": [self.w, self.h],
                "dot_y": self.cal["dot_y"], "center_offset_px": self.cal["center_offset_px"],
                "dot_mm": a.dot_mm, "bearing_sign": a.bearing_sign, "max_bearing": self.geom.max_bearing(),
                "duration": a.duration, "countdown": a.countdown, "mode": a.mode, "send": a.send,
                "port": None if a.no_serial else a.port, "parser": a.parser, "vsync": self.vsync_ok,
                "rehome": a.rehome, "home_after": a.home_after, "hold": a.hold,
                "label": a.label, "sync": a.sync, "warnings": self.warnings, **getattr(a, "extra_meta", {})}

    # ---------------------------------------------------------- phases

    def phase_at(self, now):
        """Returns (phase, trial_t). trial_t < 0 during re-homing and the countdown."""
        if self.t_start is None:
            return "setup", 0.0
        t = now - self.t_start
        if t < -self.args.countdown:
            return "rehome", t
        if t < 0:
            return "countdown", t
        if t < self.args.duration:
            return "run", t
        return "done", t

    def start(self):
        """SPACE pressed: open the log, tell the ESP32 the mode, start the countdown."""
        self.log = sl.TrialLog(log_path(self.args), self.meta())
        if self.reader:
            self.reader.attach(self.log)
            if self.args.mode:
                self.reader.send_line(f"MODE {self.args.mode}")
            for line in self.args.send:                 # each one becomes a 'sent' row in the log
                self.reader.send_line(line)
        self.t_start = time.perf_counter() + self.args.rehome + self.args.countdown
        self.log.row(time.perf_counter(), "event", self.display.get(), "countdown")
        self.pg.mouse.set_visible(False)

    # ---------------------------------------------------------- keys

    def handle_events(self):
        """Returns False when the program should stop."""
        pg = self.pg
        for event in pg.event.get():
            if event.type == pg.QUIT:
                return False
            if event.type != pg.KEYDOWN:
                continue
            if event.key == pg.K_p:                     # run_trials.py: pause after this trial
                self.pause_requested = True
            if event.key in (pg.K_ESCAPE, pg.K_q):
                if self.log:
                    self.log.row(time.perf_counter(), "event", self.display.get(), "aborted")
                return False
            if self.phase == "setup":
                self.setup_key(event)
        return True

    def setup_key(self, event):
        pg, cal = self.pg, self.cal
        step = 10 if event.mod & pg.KMOD_SHIFT else 2
        if event.key == pg.K_SPACE:
            self.start()
        elif event.key in (pg.K_UP, pg.K_DOWN):
            cal["dot_y"] += -step if event.key == pg.K_UP else step
        elif event.key in (pg.K_LEFT, pg.K_RIGHT):
            cal["center_offset_px"] += -step if event.key == pg.K_LEFT else step
            self.rebuild()
        elif event.key == pg.K_s:
            save_cal(cal, self.screen)

    # ---------------------------------------------------------- drawing

    def setup_text(self):
        a = self.args
        lines = [f"path {self.path.params}", f"D = {a.distance_mm} mm, px_per_mm = {self.cal['px_per_mm']:.3f}"
                 f"{'' if self.cal['measured'] else '  (NOT CALIBRATED: run --calibrate)'}",
                 f"fits on screen: ±{self.geom.max_bearing():.1f}°   dot row {self.cal['dot_y']}",
                 "SPACE start   ↑/↓ dot row   ←/→ move 0°   S save row+0°   Q quit"]
        if self.reader:
            lines.append(f"serial {a.port}: {self.reader.lines_seen} lines received")
        return lines + self.warnings

    def draw(self, bearing, x):
        self.screen.fill(BACKGROUND)
        self.pg.draw.circle(self.screen, (int(255 * max(0.2, min(1.0, self.args.dot_level))), 0, 0), (x, self.cal["dot_y"]), self.geom.radius_px)
        if self.phase == "setup":
            draw_text(self.pg, self.screen, self.setup_text())
        elif self.phase == "rehome":
            draw_text(self.pg, self.screen, ["re-homing to 0°"])
        elif self.phase == "countdown":
            draw_text(self.pg, self.screen, [f"starting in {-self.phase_t:.1f} s"])
        elif self.phase == "done":
            draw_text(self.pg, self.screen, ["done"])

    def target_bearing(self):
        """Re-homing (and the hold with --home-after): 0°. Countdown: start position. Done: end position."""
        if self.phase == "rehome" or (self.phase == "done" and self.args.home_after):
            return 0.0
        trial_t = min(max(self.phase_t, 0.0), self.args.duration)
        return float(self.path.bearing(trial_t))

    def frame(self):
        """Draw one frame, flip, then record what is on the screen from now on."""
        t0 = time.perf_counter()
        self.phase, self.phase_t = self.phase_at(t0)
        bearing = self.target_bearing()
        x = float(self.geom.bearing_to_x(bearing))
        self.draw(bearing, x)
        work = time.perf_counter() - t0
        self.pg.display.flip()                          # waits for vsync when available
        self.clock.tick(0 if self.vsync_ok else self.args.fps)
        t_flip = time.perf_counter()
        self.display.set(bearing, x, self.phase_t, self.phase)
        if self.reader and self.phase in ("countdown", "done"):
            self.pings.tick(t_flip, self.phase, self.reader)
        if self.log:
            self.log.row(t_flip, "frame", self.display.get())
            if self.phase == "run":
                self.stats.add(t_flip, work)

    def loop(self):
        if self.args.autostart:
            self.start()
        while self.handle_events():
            self.frame()
            if self.phase == "done" and self.phase_t > self.args.duration + self.args.hold:
                self.log.row(time.perf_counter(), "event", self.display.get(), "stop")
                return True
        return False


# ================================================================= files + serial

def log_path(args):
    if args.out.endswith((".csv", ".partial")):          # a file name (run_trials.py writes *.csv.partial)
        return args.out
    parts = [args.path, args.mode or "nomode", args.label, time.strftime("%Y%m%d-%H%M%S")]
    return os.path.join(args.out, "-".join(p for p in parts if p) + ".csv")


def start_serial(args, display):
    if args.no_serial:
        return None
    ser = sl.open_serial(args.port, args.baud)
    reader = sl.SerialReader(ser, None, display, sl.load_parser(args.parser))
    reader.start()                                      # counts lines; logs them once the trial starts
    if getattr(args, "boot_wait", 0.0) > 0:             # the port open resets the S3: gyro bias + servo hold take ~13 s
        time.sleep(args.boot_wait)
    return reader


def setup_calibration(args):
    cal = tp.load_calibration()
    if args.px_per_mm:
        cal["px_per_mm"], cal["measured"] = args.px_per_mm, True
    return cal


def main(argv=None):
    args = parse_args(argv)
    if args.dry_run:
        args.autostart = True
        args.distance_mm = args.distance_mm or 220.0
    cal = setup_calibration(args)
    pygame, screen, vsync_ok = open_display(args)
    if args.screen_width_mm:                             # visible width in mm → units per mm
        cal["px_per_mm"] = screen.get_size()[0] / args.screen_width_mm
        save_cal(cal, screen)
        if not args.calibrate and not args.distance_mm:
            pygame.quit()
            return 0
    if args.calibrate:
        if run_calibration(pygame, screen, cal):
            save_cal(cal, screen)
        pygame.quit()
        return 0
    if not args.distance_mm:
        pygame.quit()
        sys.exit("need -D/--distance-mm (servo shaft → screen, mm)")
    return run(args, pygame, screen, vsync_ok, cal)


def run(args, pygame, screen, vsync_ok, cal):
    app = TargetApp(args, pygame, screen, vsync_ok, cal)
    for w in app.warnings:
        print("WARNING:", w)
    app.reader = start_serial(args, app.display)
    try:
        app.loop()
    finally:
        if app.reader:
            app.reader.stop()
        if app.log:
            app.log.close()
            print(f"log → {app.log.path}  rows {app.log.rows}")
        pygame.quit()
    print(app.stats.report(args.fps) + ("" if app.vsync_ok else "  (no vsync: capped by clock.tick)"))
    return app


if __name__ == "__main__":
    main()
