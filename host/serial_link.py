"""Serial reader + CSV trial log for target_screen.py.

One CSV file per trial. Every row has the host time (time.perf_counter, seconds) and the bearing
of the dot that was ON THE SCREEN at that host time:

    host_t,trial_t,phase,kind,bearing_deg,x_px,line
    kind = frame   one row per display flip (written by the drawing loop)
           serial  one row per line (or decoded frame) received from the ESP32; `line` = the raw text
           sent    a line we sent to the ESP32 (e.g. "MODE PID")
           event   start / stop / serial errors
Lines starting with "#" before the column names are the header (all settings, as JSON).

Parsers are pluggable: a parser is any object with  feed(bytes) -> list of items, where an item is
a text line (str) or a decoded binary frame (dict). TextLineParser handles "LOG,..." text.
If host/telemetry.py exists, --parser telemetry (or auto) uses it, see load_parser().
"""
import csv
import json
import os
import sys
import threading
import time

COLUMNS = ["host_t", "trial_t", "phase", "kind", "bearing_deg", "x_px", "line"]


class DisplayState:
    """What is on the screen right now. The drawing loop writes it after each flip,
    the serial thread reads it. Replacing one tuple is atomic in Python, so no lock is needed."""

    def __init__(self):
        self.now = (float("nan"), float("nan"), float("nan"), "setup")  # bearing, x_px, trial_t, phase

    def set(self, bearing, x_px, trial_t, phase):
        self.now = (bearing, x_px, trial_t, phase)

    def get(self):
        return self.now


class TrialLog:
    """Thread-safe CSV writer (the drawing loop and the serial thread both write rows)."""

    def __init__(self, path, meta):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        self.file = open(path, "w", newline="")
        self.file.write("# target_screen.py trial log. Columns explained in host/serial_link.py\n")
        self.file.write("# meta=" + json.dumps(meta) + "\n")
        self.writer = csv.writer(self.file)
        self.writer.writerow(COLUMNS)
        self.rows = {"frame": 0, "serial": 0, "sent": 0, "event": 0}
        self.last_flush = time.perf_counter()

    def row(self, host_t, kind, state, line=""):
        bearing, x_px, trial_t, phase = state
        with self.lock:
            if self.file.closed:
                return
            self.writer.writerow([f"{host_t:.6f}", f"{trial_t:.6f}", phase, kind,
                                  f"{bearing:.4f}", f"{x_px:.2f}", line])
            self.rows[kind] += 1
            if host_t - self.last_flush > 1.0:          # flush about once a second
                self.file.flush()
                self.last_flush = host_t

    def close(self):
        with self.lock:
            self.file.close()


# ---------------------------------------------------------------- parsers

class TextLineParser:
    """Splits the byte stream into text lines (strips \\r\\n, undecodable bytes become '?')."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        lines = []
        while True:
            end = self.buffer.find(b"\n")
            if end < 0:
                break
            raw = bytes(self.buffer[:end])
            del self.buffer[:end + 1]
            lines.append(raw.decode("utf-8", errors="replace").rstrip("\r"))
        if len(self.buffer) > 65536:                    # binary junk with no newline: don't grow forever
            self.buffer.clear()
        return lines


class FunctionParser:
    """Adapter for a module function  parse(buffer: bytearray) -> (items, n_bytes_used)."""

    def __init__(self, parse):
        self.parse = parse
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        items, used = self.parse(self.buffer)
        del self.buffer[:used]
        return list(items)


def load_parser(name):
    """name = text | telemetry | auto. telemetry.py may offer either
       class Parser with feed(bytes) -> items      (preferred), or
       def parse(buffer) -> (items, n_bytes_used)."""
    if name == "text":
        return TextLineParser()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import telemetry
    except ImportError:
        if name == "telemetry":
            raise
        return TextLineParser()                         # auto, no telemetry.py → text
    if hasattr(telemetry, "Parser"):
        return telemetry.Parser()
    if hasattr(telemetry, "parse"):
        return FunctionParser(telemetry.parse)
    raise ImportError("telemetry.py has neither Parser nor parse()")


def item_to_text(item):
    """Text lines are stored as they are; decoded frames (dicts) as one JSON object."""
    return item if isinstance(item, str) else json.dumps(item)


# ---------------------------------------------------------------- serial port

def open_serial(port, baud):
    """Open the port WITHOUT toggling DTR/RTS: on the ESP32-S3 USB-Serial-JTAG some
    DTR/RTS combinations reset the chip (it would then redo its gyro calibration)."""
    import serial                                       # pyserial
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = port, baud, 0.05
    try:
        ser.dtr = False
        ser.rts = False
    except (OSError, ValueError):
        pass                                            # some ports (e.g. test ptys) can't do this
    ser.open()
    return ser


class SerialReader(threading.Thread):
    """Background thread: read bytes → parser → one 'serial' row per item, stamped with
    the host time the bytes arrived and the dot bearing on the screen at that moment."""

    def __init__(self, ser, log, display, parser):
        super().__init__(daemon=True)
        self.ser, self.log, self.display, self.parser = ser, log, display, parser
        self.stop_event = threading.Event()
        self.error = None
        self.lines_seen = 0                             # shown on the setup screen (is the ESP32 talking?)
        self.last_header = None                         # "LOG Header: ..." printed at boot, before the trial

    def run(self):
        while not self.stop_event.is_set():
            try:
                data = self.ser.read(max(1, self.ser.in_waiting))
            except Exception as exc:                    # unplugged, port closed, ...
                self.error = repr(exc)
                print("serial error:", self.error)
                if self.log:
                    self.log.row(time.perf_counter(), "event", self.display.get(), "serial_error " + self.error)
                return
            if not data:
                continue
            host_t = time.perf_counter()                # as soon as read() returned
            state = self.display.get()
            items = self.parser.feed(data)
            self.lines_seen += len(items)
            if self.log is None:                        # trial not started yet: only count
                self.remember_header(items)
                continue
            for item in items:
                self.log.row(host_t, "serial", state, item_to_text(item))

    def remember_header(self, items):
        for item in items:
            if isinstance(item, str) and item.startswith("LOG Header"):
                self.last_header = item

    def attach(self, log):
        """Start logging. The column-name line from boot goes in first, so the analysis finds it."""
        if self.last_header:
            log.row(time.perf_counter(), "serial", self.display.get(), self.last_header)
        self.log = log

    def send_line(self, text):
        self.ser.write((text + "\n").encode())
        self.ser.flush()
        if self.log:
            self.log.row(time.perf_counter(), "sent", self.display.get(), text)

    def stop(self):
        self.stop_event.set()
        self.join(timeout=1.0)
        try:
            self.ser.close()
        except Exception:
            pass
