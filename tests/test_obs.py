"""M11: the OBS debug frame (ver_type 0x13) in host/telemetry.py. Run: python3 -m pytest -q tests/test_obs.py"""
import struct

import telemetry as t


def obs_frame(seq, t_us, obs, residual, flags=0b111):
    n = len(obs)
    body = struct.pack("<BHIB", 0x13, seq, t_us, n) + struct.pack(f"<{n}f", *obs) + struct.pack("<fB", residual, flags)
    return b"\xA5\x5A" + body + struct.pack("<H", t.crc16_ccitt_false(body))


OBS = [0.02, 0.01, 0.08, 3.0, 3.2, 0.01, 0.5, 1.0, 0.4, 0.0, 0.15]


def test_obs_size():
    assert len(obs_frame(1, 0, OBS, 1.5)) == 17 + 4 * 11 == 61


def test_obs_decodes():
    (item,) = [x for x in t.Parser().feed(obs_frame(9, 180000, OBS, 1.5)) if isinstance(x, dict)]
    assert item["kind"] == "obs" and item["seq"] == 9
    assert len(item["obs"]) == 11 and abs(item["obs"][3] - 3.0) < 1e-6
    assert abs(item["residual"] - 1.5) < 1e-6


def test_obs_between_samples_and_split():
    s1 = t.encode_sample(seq=9, t_us=180000, cx=80.0, frame_age_ms=140, e=0.0, theta_cmd=0.0,
                         pan=0.0, I=0.0, mode=1, flags=0b101)
    data = s1 + obs_frame(9, 180000, OBS, -2.0) + b"junk\x00\xA5" + s1
    p = t.Parser()
    items = []
    for i in range(0, len(data), 7):
        items += p.feed(data[i:i + 7])
    kinds = [x.get("kind", "sample") for x in items if isinstance(x, dict)]
    assert kinds.count("obs") == 1 and len(kinds) == 3


def test_obs_bad_crc_rejected():
    f = bytearray(obs_frame(3, 60000, OBS, 0.5))
    f[20] ^= 0xFF
    assert not [x for x in t.Parser().feed(bytes(f)) if isinstance(x, dict) and x.get("kind") == "obs"]
