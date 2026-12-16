"""host/telemetry.py: resync, CRC, split reads, drop counting. Run: python3 -m pytest tests -v"""
import random
import struct

import pytest

import telemetry as t


def sample(seq, **kw):
    base = dict(seq=seq, t_us=1_000_000 + 20_000 * seq, cx=80.0 + (seq % 7), frame_age_ms=140,
                e=0.01 * (seq % 5), theta_cmd=1.5, pan=1.2, I=0.002, mode=0, flags=0b101)
    base.update(kw)
    return t.encode_sample(**base)


def feed_all(parser, data, chunk_sizes=None, rng=None):
    out, i = [], 0
    while i < len(data):
        n = rng.randint(1, 40) if rng else (chunk_sizes or len(data))
        out += parser.feed(data[i:i + n])
        i += n
    return out


def samples(items):
    return [x for x in items if isinstance(x, dict)]


def test_crc_check_value():
    assert t.crc16_ccitt_false(b"123456789") == 0x29B1


def test_golden_frame():
    f = t.encode_sample(seq=7, t_us=123456, cx=81.3, frame_age_ms=142, e=0.0226, theta_cmd=-3.25,
                        pan=-2.91, I=0.0123, mode=1, flags=0b101)
    assert f.hex() == "a55a11070040e201002d038e00e200bbfeddfe7b000105c483"
    assert len(f) == t.SAMPLE_SIZE == 25
    (item,) = t.Parser().feed(f)
    assert item["seq"] == 7 and item["cx"] == 81.3 and item["pan"] == -2.91 and item["theta_cmd"] == -3.25
    assert item["mode"] == "RL" and item["target_fresh"] and item["pan_valid"] and not item["clamped"]
    assert item["time_s"] == pytest.approx(0.123456)


def test_invalid_target_and_saturation():
    (item,) = t.Parser().feed(t.encode_sample(cx=None, e=5.0, pan=400.0, I=float("nan")))
    assert item["cx"] is None and not item["target_valid"]
    assert item["e"] == pytest.approx(3.2767)          # saturated, not wrapped
    assert item["pan"] == pytest.approx(327.67)
    assert item["I"] == pytest.approx(-3.2768)         # NaN marker


def test_every_split_point():
    data = sample(1) + t.encode_text("TIMING,250,20.00") + sample(2)
    for cut in range(1, len(data)):
        p = t.Parser()
        items = p.feed(data[:cut]) + p.feed(data[cut:])
        assert [x["seq"] for x in samples(items)] == [1, 2]
        assert "TIMING,250,20.00" in items
        assert p.stats["crc_errors"] == 0


def test_one_byte_at_a_time():
    data = b"".join(sample(i) for i in range(50))
    p = t.Parser()
    items = feed_all(p, data, chunk_sizes=1)
    assert [x["seq"] for x in items] == list(range(50))
    assert p.stats["dropped"] == 0


def test_random_garbage_between_frames():
    rng = random.Random(1)
    stream, expected = bytearray(), []
    for seq in range(500):
        stream += bytes(rng.randrange(256) for _ in range(rng.randrange(0, 30)))
        if rng.random() < 0.1:
            stream += b"\xA5\x5A" + bytes(rng.randrange(256) for _ in range(rng.randrange(0, 30)))  # fake syncs
        if rng.random() < 0.05:
            stream += b"\xA5\x5A\x11"                                   # torn frame start
        stream += sample(seq)
        expected.append(seq)
    p = t.Parser()
    got = [x["seq"] for x in samples(feed_all(p, bytes(stream), rng=rng))]
    assert got == expected
    assert p.stats["frames"] == 500 and p.stats["dropped"] == 0


def test_corrupted_frames_are_rejected_and_counted():
    rng = random.Random(2)
    stream, good, bad = bytearray(), [], 0
    for seq in range(400):
        f = bytearray(sample(seq))
        if rng.random() < 0.2:
            pos = rng.randrange(2, len(f))                              # flip a bit after the sync
            f[pos] ^= 1 << rng.randrange(8)
            bad += 1
        else:
            good.append(seq)
        stream += f
    p = t.Parser()
    got = [x["seq"] for x in samples(feed_all(p, bytes(stream), rng=rng))]
    assert got == good
    assert p.stats["crc_errors"] > 0.8 * bad                         # a flipped type byte is skipped, not a CRC error
    assert p.stats["dropped"] == bad                                  # missing seqs show up as drops


def test_truncated_frames():
    """Frames cut short (a reset in the middle of a write) never eat the next good frame."""
    rng = random.Random(3)
    stream, good = bytearray(), []
    for seq in range(300):
        f = sample(seq)
        if rng.random() < 0.15:
            stream += f[:rng.randrange(1, len(f))]
        else:
            stream += f
            good.append(seq)
    got = [x["seq"] for x in samples(feed_all(t.Parser(), bytes(stream), rng=rng))]
    assert got == good


def test_sync_bytes_inside_payload():
    # seq 0x5AA5 puts "A5 5A" inside the frame
    f = t.encode_sample(seq=0x5AA5, t_us=0x5AA55AA5)
    assert f[2:].find(b"\xA5\x5A") >= 0
    items = t.Parser().feed(b"\xA5" + f + f)
    assert [x["seq"] for x in items] == [0x5AA5, 0x5AA5]


def test_text_frames_and_boot_text():
    data = b"ESP-ROM:esp32s3-20210327\r\nCamera ready\n" + sample(0) + t.encode_text("ACK MODE RL") + sample(1)
    items = t.Parser().feed(data)
    assert items[0] == "ESP-ROM:esp32s3-20210327" and items[1] == "Camera ready"
    assert "ACK MODE RL" in items and len(samples(items)) == 2


def test_pred_mode_and_flag():
    (item,) = t.Parser().feed(t.encode_sample(mode=2, flags=0x80))
    assert item["mode"] == "PRED" and item["pred_have"] and not item["dropped"]


def test_long_text_is_cut():
    f = t.encode_text("x" * 100)
    assert f[3] == 64
    assert t.Parser().feed(f) == ["x" * 64]


def test_drop_counter_and_seq_wrap():
    p = t.Parser()
    seqs = [65533, 65534, 65535, 0, 1, 5, 6]                          # wrap, then 3 missing
    p.feed(b"".join(t.encode_sample(seq=s, t_us=1000 + 20000 * i) for i, s in enumerate(seqs)))
    assert p.stats["dropped"] == 3 and p.stats["reboots"] == 0


def test_reboot_is_a_new_segment():
    p = t.Parser()
    items = p.feed(sample(4000) + sample(4001) + t.encode_sample(seq=1, t_us=50_000))
    assert p.stats["reboots"] == 1 and p.stats["dropped"] == 0
    assert items[-1].get("new_segment")


def test_time_unwraps_across_32_bit_microseconds():
    # t_us is u32: it wraps after 2^32 µs (71.6 min). time_s must keep rising by 20 ms per tick,
    # OBS frames (same t_us as their SAMPLE) get the same time, and it is not counted as a reboot.
    p = t.Parser()
    t0 = 2**32 - 3 * 20_000 + 1234
    data = b""
    for k in range(7):
        tu = (t0 + 20_000 * k) & 0xFFFFFFFF
        data += t.encode_sample(seq=100 + k, t_us=tu)
        if hasattr(t, "encode_obs"):                          # OBS frames come in M11; before that, SAMPLE only
            data += t.encode_obs(100 + k, tu, [0.0] * 11, 0.0)
    items = feed_all(p, data, rng=random.Random(9))
    times = [x["time_s"] for x in samples(items) if x.get("kind", "sample") == "sample"]
    obs = [x["time_s"] for x in samples(items) if x.get("kind") == "obs"]
    assert p.stats["reboots"] == 0 and p.stats["dropped"] == 0 and p.stats["wraps"] == 1
    assert times == pytest.approx([(t0 + 20_000 * k) / 1e6 for k in range(7)], abs=1e-9)
    if obs:
        assert obs == pytest.approx(times, abs=1e-9)
    assert all(b - a == pytest.approx(0.02, abs=1e-9) for a, b in zip(times, times[1:]))
    # a reboot afterwards still starts a new segment with the time base from 0
    items = p.feed(t.encode_sample(seq=1, t_us=40_000))
    assert items[-1]["new_segment"] and items[-1]["time_s"] == pytest.approx(0.04)


def test_function_form():
    data = sample(1) + sample(2)[:10]
    items, used = t.parse(bytearray(data))
    assert [x["seq"] for x in items] == [1] and used == 25


def test_bounded_memory_on_pure_noise():
    rng = random.Random(4)
    p = t.Parser()
    for _ in range(200):
        p.feed(bytes(rng.randrange(256) for _ in range(1000)))
    assert len(p.buffer) < t.SAMPLE_SIZE + t.TEXT_MAX + 6
    assert len(p.loose) <= t.LOOSE_MAX
