"""Framing aid for the demo video: the demo label at its real position and the dot sweeping slowly over +-13 deg (the clips use up to +-12).
No serial (the board is parked servo-off). Q/ESC quits. Usage: .venv/bin/python host/demo_frame.py -D 341 [--seconds 180]"""
import sys
import target_screen as ts
import demo_run as dr

def main():
    secs = "180"
    argv = sys.argv[1:]
    if "--seconds" in argv:
        i = argv.index("--seconds"); secs = argv[i + 1]; del argv[i:i + 2]
    args = ts.parse_args(argv + ["--path", "sine", "--amp", "13", "--freq", "0.05", "--duration", secs, "--countdown", "0.5", "--rehome", "0.5",
                                 "--no-serial", "--dot-level", "0.5", "--autostart"])
    args.extra_meta = {"trial": {"mode": "PRED_L", "path": "sine30"}}
    pg, screen, vs = ts.open_display(args)
    cal = ts.setup_calibration(args)
    app = dr.LabelApp(args, pg, screen, vs, cal)
    app.reader = None
    app.loop()

if __name__ == "__main__":
    main()
