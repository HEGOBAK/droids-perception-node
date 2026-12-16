# Protocol: board ↔ laptop (M7)

[Path](../README.md) · Used from [M7](../Learning/M7.md) on.

One USB cable. Board → laptop: binary frames. Laptop → board: short ASCII lines.

## Frames (board → laptop)

All little-endian. Every frame starts with the sync bytes `A5 5A`, then a `ver_type` byte: version in the high nibble (1), type in the low nibble. The CRC is **CRC-16/CCITT-FALSE** (poly 0x1021, init 0xFFFF, no reflection, xorout 0; check value `"123456789"` → `0x29B1`), stored little-endian, over every byte after the sync and before the CRC.

### SAMPLE, `ver_type = 0x11`, 25 bytes, one per control tick (50 Hz)

| Offset | Size | Type | Field | Meaning |
|---:|---:|---|---|---|
| 0 | 2 | u8[2] | sync | `A5 5A` |
| 2 | 1 | u8 | ver_type | `0x11` |
| 3 | 2 | u16 | seq | tick counter, wraps at 65536. A gap = lost frames |
| 5 | 4 | u32 | t_us | `esp_timer_get_time()` at the tick, low 32 bits (wraps every 71.6 min) |
| 9 | 2 | i16 | cx | cx × 10 (0…1599); **−1 = no valid target** |
| 11 | 2 | u16 | frame_age_ms | age of the camera result used; 65535 = none yet |
| 13 | 2 | i16 | e | e × 10⁴ |
| 15 | 2 | i16 | theta_cmd | servo command after limits, centi-degrees |
| 17 | 2 | i16 | pan_meas | gyro pan angle, centi-degrees |
| 19 | 2 | i16 | I | integral × 10⁴ |
| 21 | 1 | u8 | mode | 0 = PID, 1 = RL, 2 = PRED (M9), 3 = TEST (M8) |
| 22 | 1 | u8 | flags | bit 0 target fresh · 1 clamped · 2 pan valid · 3 pan saturated · 4 RL active · 5 RL fallback · 6 frames dropped before this one · 7 predictor has an estimate (M9; 0 before) |
| 23 | 2 | u16 | crc | over bytes 2…22 |

i16 fields: round half away from zero (C `roundf`), saturate at ±32767, −32768 = NaN.
Python: `struct.Struct('<2sBHIhHhhhhBBH')`, size 25.

Golden frame (seq 7, t 123456, cx 81.3, age 142, e 0.0226, θ −3.25, pan −2.91, I 0.0123, RL, flags 0b101):
`a5 5a 11 07 00 40 e2 01 00 2d 03 8e 00 e2 00 bb fe dd fe 7b 00 01 05 c4 83`

### TEXT, `ver_type = 0x12`

`A5 5A 12 N <N bytes UTF-8, N ≤ 64> crc16`, CRC over `12 N text`. Carries TIMING, POLICY, ACK/NAK and anything `ESP_LOG` prints.

### OBS (M11 debug), `ver_type = 0x13`, 17 + 4n bytes

Sent right after that tick's SAMPLE, only in MODE RL and only when OBS logging is on. For n = 11 it's 61 bytes.

| Offset | Size | Field |
|---:|---:|---|
| 0 | 2 | sync `A5 5A` |
| 2 | 1 | ver_type `0x13` |
| 3 | 2 | seq (same as the tick's SAMPLE) |
| 5 | 4 | t_us |
| 9 | 1 | n (number of policy inputs) |
| 10 | 4n | inputs, float32 |
| 10+4n | 4 | residual before any fallback, float32, deg |
| 14+4n | 1 | flags: bit 0 policy accepted the inputs · 1 base is PI+pred · 2 residual applied |
| 15+4n | 2 | crc over bytes 2 … 14+4n |

Bytes that aren't part of a frame (boot messages, a panic) are skipped and counted by the parser; whole printable lines are passed on as text.

## Commands (laptop → board)

ASCII, one per line, `\n` ends it, `\r` ignored, at most 32 characters.

| Line | Effect | Answer |
|---|---|---|
| `MODE PID` | PI only | `ACK MODE PID` |
| `MODE PRED` | PI + predictor (M9) | `ACK MODE PRED` |
| `MODE RL` | base + RL residual (M11) | `ACK MODE RL` |
| `OBS ON` / `OBS OFF` | OBS debug frames (M11) | `ACK OBS ON` |
| `TEST HOLD <deg>` / `TEST STEP` / `TEST REV` | system-ID sequences (M8); any `MODE` ends them | `ACK TEST STEP`, then text `TEST STEP DONE` |
| `ZERO` | pan angle = 0 now | `ACK ZERO` |
| `TRIM <µs>` | servo trim, −100…100 | `ACK TRIM 12` |
| anything else | nothing | `NAK <line>` |

## Bandwidth

25 B × 50 Hz = 1,250 B/s. That's 11 % of a 115200-baud UART, and far below 1 % of USB full speed. M6's CSV lines are about 3,750 B/s.
