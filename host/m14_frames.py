"""M14: reader for the raw-frame stream of firmware CAM_STREAM (cam_stream_main.c).
Text packet: 'FRM1 seq t_us w h exp20 gain vts hts manual sum32' + h hex rows (w*2 bytes RGB565 each) + 'FEND'."""
import threading
import time

import numpy as np


def rgb565_to_rgb(buf, w, h):
    v = np.frombuffer(buf, dtype=">u2").reshape(h, w).astype(np.uint16)       # high byte first (as vision.c)
    r = ((v >> 11) & 31) * 255 // 31
    g = ((v >> 5) & 63) * 255 // 63
    b = (v & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.uint8)


class FrameReader(threading.Thread):
    """Reads lines from a pyserial port; keeps (t_mac_recv, header dict, raw bytes) for every frame whose checksum is right."""

    def __init__(self, ser):
        super().__init__(daemon=True)
        self.ser, self.frames, self.bad, self.stop_flag, self.other = ser, [], 0, False, []
        self.lock = threading.Lock()

    def run(self):
        buf, cur, rows = b"", None, []
        t_hdr = 0.0
        while not self.stop_flag:
            chunk = self.ser.read(1)                       # returns as soon as a byte is there (read(65536) waited for the 50 ms timeout)
            if not chunk:
                continue
            t_first = time.time()
            chunk += self.ser.read(self.ser.in_waiting)
            t_chunk = t_first              # first byte of this chunk seen (header line is at its start when a frame starts)
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                ln = ln.strip()
                if ln.startswith(b"FRM1 "):
                    f = ln.split()
                    try:
                        cur = dict(seq=int(f[1]), t_us=int(f[2]), w=int(f[3]), h=int(f[4]), exp20=int(f[5]), gain=int(f[6]),
                                   vts=int(f[7]), hts=int(f[8]), manual=int(f[9]), sum32=int(f[10]))
                    except (ValueError, IndexError):
                        cur = None
                    rows = []
                    t_hdr = t_chunk
                elif ln == b"FEND":
                    if cur is not None and len(rows) == cur["h"]:
                        try:
                            payload = bytes.fromhex(b"".join(rows).decode())
                            if (sum(payload) & 0xFFFFFFFF) == cur["sum32"] and len(payload) == cur["w"] * cur["h"] * 2:
                                with self.lock:
                                    cur['t_hdr'] = t_hdr
                                self.frames.append((time.time(), cur, payload))
                            else:
                                self.bad += 1
                        except ValueError:
                            self.bad += 1
                    else:
                        self.bad += 1
                    cur, rows = None, []
                elif cur is not None and len(ln) == cur["w"] * 4 and len(rows) < cur["h"]:
                    rows.append(ln)
                elif ln:
                    self.other.append(ln[:120])
