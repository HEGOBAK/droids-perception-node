"""host/telemetry.py: parser for the board -> laptop binary frames (docs/PROTOCOL.md)."""
import math
import struct

SYNC = b"\xA5\x5A"
SAMPLE_SIZE = 25
TEXT_MAX = 64
LOOSE_MAX = 256
TYPE_SAMPLE = 0x11
TYPE_TEXT = 0x12
TYPE_OBS = 0x13
OBS_MAX_N = 32
MODES = {0: "PID", 1: "RL", 2: "PRED", 3: "TEST"}
_BODY = struct.Struct("<2sBHIhHhhhhBB")      # 23 bytes, CRC follows
_FULL = struct.Struct("<2sBHIhHhhhhBBH")     # 25 bytes
_U32 = 1 << 32
_HALF = 1 << 31


def crc16_ccitt_false(data) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def to_i16(x, scale) -> int:
    """round half away from zero, saturate at +-32767, NaN -> -32768."""
    if x is None or math.isnan(x):
        return -32768
    v = x * scale
    if math.isinf(v):
        return 32767 if v > 0 else -32767
    r = math.floor(abs(v) + 0.5)
    r = -r if v < 0 else r
    return max(-32767, min(32767, int(r)))


def encode_sample(seq=0, t_us=0, cx=None, frame_age_ms=65535, e=0.0, theta_cmd=0.0, pan=0.0,
                  I=0.0, mode=0, flags=0) -> bytes:
    cx_raw = -1 if cx is None else max(0, to_i16(cx, 10))
    age = 65535 if frame_age_ms is None else max(0, min(65535, int(frame_age_ms)))
    body = _BODY.pack(SYNC, 0x11, seq & 0xFFFF, t_us & 0xFFFFFFFF, cx_raw, age,
                      to_i16(e, 1e4), to_i16(theta_cmd, 100), to_i16(pan, 100), to_i16(I, 1e4),
                      mode & 0xFF, flags & 0xFF)
    return body + struct.pack("<H", crc16_ccitt_false(body[2:]))


def encode_text(text: str) -> bytes:
    raw = text.encode("utf-8")[:TEXT_MAX]
    body = bytes([TYPE_TEXT, len(raw)]) + raw
    return SYNC + body + struct.pack("<H", crc16_ccitt_false(body))


def _i16(v, scale):
    return v / scale                 # -32768 (NaN marker) decodes to -3.2768 on purpose


class Parser:
    def __init__(self):
        self.buffer = bytearray()
        self.loose = bytearray()
        self.stats = {"frames": 0, "text_frames": 0, "crc_errors": 0, "dropped": 0,
                      "reboots": 0, "wraps": 0, "skipped": 0}
        self._prev_seq = None
        self._prev_t = None
        self._epoch = 0

    # -- loose bytes: boot text, panics, anything outside a frame --------------------------
    def _to_loose(self, data, out):
        self.stats["skipped"] += len(data)
        self.loose += data
        while True:
            i = self.loose.find(b"\n")
            if i < 0:
                break
            line = bytes(self.loose[:i]).replace(b"\r", b"")
            del self.loose[:i + 1]
            if line and all(32 <= c < 127 or c == 9 for c in line):
                out.append(line.decode("ascii"))
        if len(self.loose) > LOOSE_MAX:
            del self.loose[:-LOOSE_MAX]

    # -- sample bookkeeping ----------------------------------------------------------------
    def _sample(self, f):
        (_, _, seq, t_us, cx, age, e, th, pan, i_, mode, flags, _) = _FULL.unpack(f)
        new_segment = False
        if self._prev_seq is None:
            new_segment = True
        else:
            delta = (seq - self._prev_seq) & 0xFFFF
            if t_us < self._prev_t:
                if self._prev_t - t_us > _HALF and delta < 1000:
                    self._epoch += _U32
                    self.stats["wraps"] += 1
                    self.stats["dropped"] += max(delta - 1, 0)
                else:
                    self.stats["reboots"] += 1
                    self._epoch = 0
                    new_segment = True
            elif 2 <= delta < 32768:
                self.stats["dropped"] += delta - 1
        self._prev_seq, self._prev_t = seq, t_us
        self.stats["frames"] += 1
        return {
            "kind": "sample", "seq": seq, "t_us": t_us, "time_s": (self._epoch + t_us) / 1e6,
            "cx": None if cx < 0 else cx / 10, "frame_age_ms": None if age == 65535 else age,
            "e": _i16(e, 1e4), "theta_cmd": th / 100, "pan": pan / 100, "I": _i16(i_, 1e4),
            "mode": MODES.get(mode, str(mode)), "flags": flags, "new_segment": new_segment,
            "target_valid": cx >= 0, "target_fresh": bool(flags & 1), "clamped": bool(flags & 2),
            "pan_valid": bool(flags & 4), "pan_sat": bool(flags & 8), "rl_active": bool(flags & 16),
            "rl_fallback": bool(flags & 32), "dropped": bool(flags & 64), "pred_have": bool(flags & 128),
        }

    def feed(self, data) -> list:
        out = []
        buf = self.buffer
        buf += data
        while True:
            i = buf.find(SYNC)
            if i < 0:
                keep = 1 if buf and buf[-1] == SYNC[0] else 0
                if len(buf) > keep:
                    self._to_loose(bytes(buf[:len(buf) - keep]), out)
                    del buf[:len(buf) - keep]
                break
            if i > 0:
                self._to_loose(bytes(buf[:i]), out)
                del buf[:i]
            if len(buf) < 3:
                break
            vt = buf[2]
            if vt == TYPE_SAMPLE:
                if len(buf) < SAMPLE_SIZE:
                    break
                f = bytes(buf[:SAMPLE_SIZE])
                if crc16_ccitt_false(f[2:23]) != struct.unpack_from("<H", f, 23)[0]:
                    self.stats["crc_errors"] += 1
                    self._to_loose(bytes(buf[:1]), out)
                    del buf[:1]
                    continue
                out.append(self._sample(f))
                del buf[:SAMPLE_SIZE]
            elif vt == TYPE_TEXT:
                if len(buf) < 4:
                    break
                n = buf[3]
                if n > TEXT_MAX:
                    self._to_loose(bytes(buf[:1]), out)
                    del buf[:1]
                    continue
                total = 4 + n + 2
                if len(buf) < total:
                    break
                f = bytes(buf[:total])
                if crc16_ccitt_false(f[2:4 + n]) != struct.unpack_from("<H", f, 4 + n)[0]:
                    self.stats["crc_errors"] += 1
                    self._to_loose(bytes(buf[:1]), out)
                    del buf[:1]
                    continue
                self.stats["text_frames"] += 1
                out.append(f[4:4 + n].decode("utf-8", errors="replace"))
                del buf[:total]
            elif vt == TYPE_OBS:                # M11 debug frame: 17 + 4n bytes (docs/PROTOCOL.md)
                if len(buf) < 10:
                    break
                n = buf[9]
                if n == 0 or n > OBS_MAX_N:
                    self._to_loose(bytes(buf[:1]), out)
                    del buf[:1]
                    continue
                total = 17 + 4 * n
                if len(buf) < total:
                    break
                f = bytes(buf[:total])
                if crc16_ccitt_false(f[2:total - 2]) != struct.unpack_from("<H", f, total - 2)[0]:
                    self.stats["crc_errors"] += 1
                    self._to_loose(bytes(buf[:1]), out)
                    del buf[:1]
                    continue
                seq, t_us = struct.unpack_from("<HI", f, 3)
                obs = list(struct.unpack_from(f"<{n}f", f, 10))
                residual, flags = struct.unpack_from("<fB", f, 10 + 4 * n)
                self.stats["obs_frames"] = self.stats.get("obs_frames", 0) + 1
                out.append({"kind": "obs", "seq": seq, "t_us": t_us, "time_s": (self._epoch + t_us) / 1e6,
                            "obs": obs, "residual": residual, "ok": bool(flags & 1),
                            "base_pred": bool(flags & 2), "applied": bool(flags & 4), "flags": flags})
                del buf[:total]
            else:                       # unknown type (or a corrupted type byte): skip one byte
                self._to_loose(bytes(buf[:1]), out)
                del buf[:1]
        return out


def parse(buf):
    """Stateless form: (items, bytes_used). A partial frame at the end is left unused."""
    p = Parser()
    items = p.feed(bytes(buf))
    return items, len(buf) - len(p.buffer)
