"""A pretend ESP32 on a pseudo-terminal, for tests without hardware.

It prints "LOG,time_s,fresh,pan,imu_valid" at 50 Hz. The pan angle follows the target the way a
slow robot would: it sees the target `latency_s` late (camera) and then moves with a first-order
lag `tau_s` (servo). The target is read from a callable (the bearing on the screen right now).
Like the real thing, lines arrive in bursts (random extra USB/log delay up to `burst_s`),
and the device clock has its own zero and drifts by `drift_ppm`.
It repeats the "LOG Header:" line every second (the host may open the port after boot).
It remembers, for every row, the bearing that was on the screen at that instant → expected error.
"""
import os
import pty
import random
import threading
import time
from collections import deque


class FakeEsp32(threading.Thread):
    def __init__(self, get_bearing, latency_s=0.15, tau_s=0.08, burst_s=0.03,
                 drift_ppm=40.0, period_s=0.02, seed=1, mode_params=None, noise_deg=0.0, drift_deg_s=0.0):
        super().__init__(daemon=True)
        self.master, slave = pty.openpty()
        self.port = os.ttyname(slave)
        self.get_bearing = get_bearing
        self.latency_s, self.tau_s, self.burst_s = latency_s, tau_s, burst_s
        self.drift, self.period = 1 + drift_ppm * 1e-6, period_s
        self.rng = random.Random(seed)
        self.stop_event = threading.Event()
        self.truth = []                        # (device_t, bearing on screen, pan) per row
        self.received = b""
        self.t0 = time.perf_counter()
        self.mode_params = mode_params or {}   # {"PID": (latency_s, tau_s), ...}: honour "MODE x" lines
        self.noise_deg = noise_deg             # gaussian noise on the reported pan (IMU noise)
        self.drift_deg_s = drift_deg_s         # gyro drift: the REPORTED pan creeps, the real one doesn't
        self.modes_seen = []
        self.lines_done = 0

    def device_time(self, now):
        return 1000.0 + (now - self.t0) * self.drift          # own zero, own clock rate

    def seen_target(self, history, now):
        """What the camera sees: the bearing from latency_s ago."""
        while len(history) > 1 and history[1][0] <= now - self.latency_s:
            history.popleft()
        return history[0][1]

    def run(self):
        os.write(self.master, b"boot text\n")
        history, pan, pending, next_t = deque(), 0.0, [], time.perf_counter()
        while not self.stop_event.is_set():
            if len(self.truth) % 50 == 0:                         # header again every second
                pending.append("LOG Header: time_s,fresh,pan,imu_valid\n")
            next_t += self.period
            time.sleep(max(0.0, next_t - time.perf_counter()))
            now = time.perf_counter()
            b = self.get_bearing()
            history.append((now, b))
            target = self.seen_target(history, now)
            if target == target:                                  # not NaN
                pan += (target - pan) * min(1.0, self.period / self.tau_s)
            dev_t = self.device_time(now)
            reported = pan + self.rng.gauss(0.0, self.noise_deg) + self.drift_deg_s * (now - self.t0)
            self.truth.append((dev_t, b, reported))
            pending.append(f"LOG,{dev_t:.4f},1,{reported:.4f},1\n")
            self.flush_maybe(pending)
            self.read_input()

    def flush_maybe(self, pending):
        """Send the queued lines now, or keep them a bit (bursty USB / logger task)."""
        if self.rng.random() < 0.5 or len(pending) * self.period >= self.burst_s:
            os.write(self.master, "".join(pending).encode())
            pending.clear()

    def read_input(self):
        import select
        while select.select([self.master], [], [], 0)[0]:
            self.received += os.read(self.master, 1024)
        lines = self.received.split(b"\n")
        for line in lines[self.lines_done:-1]:                    # complete lines not handled yet
            if line.startswith(b"MODE "):
                mode = line[5:].decode().strip()
                self.modes_seen.append(mode)
                if mode in self.mode_params:
                    self.latency_s, self.tau_s = self.mode_params[mode]
        self.lines_done = len(lines) - 1

    def stop(self):
        self.stop_event.set()
        self.join(timeout=1.0)
