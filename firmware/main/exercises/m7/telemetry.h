#pragma once
// M7: 25-byte SAMPLE frame (docs/PROTOCOL.md). All little-endian, packed.
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

typedef struct __attribute__((packed)) {
    uint8_t sync[2];  uint8_t ver_type;  uint16_t seq;  uint32_t t_us;
    int16_t cx_x10;   uint16_t frame_age_ms;  int16_t e_x1e4;
    int16_t theta_cmd_cdeg;  int16_t pan_meas_cdeg;  int16_t i_x1e4;
    uint8_t mode;  uint8_t flags;  uint16_t crc;
} telemetry_frame_t;
_Static_assert(sizeof(telemetry_frame_t) == 25, "frame must be 25 bytes");
_Static_assert(offsetof(telemetry_frame_t, crc) == 23, "crc must sit at byte 23");

enum { MODE_PID = 0, MODE_RL = 1, MODE_PRED = 2, MODE_TEST = 3 };
enum {
    FLAG_TARGET_FRESH = 1 << 0, FLAG_CLAMPED = 1 << 1, FLAG_PAN_VALID = 1 << 2, FLAG_PAN_SAT = 1 << 3,
    FLAG_RL_ACTIVE = 1 << 4, FLAG_RL_FALLBACK = 1 << 5, FLAG_DROPPED = 1 << 6, FLAG_PRED_HAVE = 1 << 7,
};

// round half away from zero, saturate at +-32767, NaN -> -32768
int16_t to_i16(float x, float scale);

// CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF. check("123456789") = 0x29B1
uint16_t crc16_ccitt_false(const uint8_t *data, size_t length);

// Fill a SAMPLE frame (sync, ver_type, CRC included). cx_valid=false -> cx = -1.
void telemetry_fill(telemetry_frame_t *f, uint16_t seq, uint32_t t_us, float cx, bool cx_valid,
                    uint16_t frame_age_ms, float e, float theta_cmd_deg, float pan_deg, float I,
                    uint8_t mode, uint8_t flags);
