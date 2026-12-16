#include "telemetry.h"
#include <math.h>
#include <string.h>

int16_t to_i16(float x, float scale)
{
    if (isnan(x)) return INT16_MIN;
    float v = roundf(x * scale);
    if (v > 32767.0f) return 32767;
    if (v < -32767.0f) return -32767;
    return (int16_t)v;
}

uint16_t crc16_ccitt_false(const uint8_t *data, size_t length)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < length; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; bit++)
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

void telemetry_fill(telemetry_frame_t *f, uint16_t seq, uint32_t t_us, float cx, bool cx_valid,
                    uint16_t frame_age_ms, float e, float theta_cmd_deg, float pan_deg, float I,
                    uint8_t mode, uint8_t flags)
{
    memset(f, 0, sizeof(*f));
    f->sync[0] = 0xA5;
    f->sync[1] = 0x5A;
    f->ver_type = 0x11;
    f->seq = seq;
    f->t_us = t_us;
    int16_t cx10 = to_i16(cx, 10.0f);
    f->cx_x10 = (!cx_valid || cx10 < 0) ? -1 : cx10;
    f->frame_age_ms = frame_age_ms;
    f->e_x1e4 = to_i16(e, 1e4f);
    f->theta_cmd_cdeg = to_i16(theta_cmd_deg, 100.0f);
    f->pan_meas_cdeg = to_i16(pan_deg, 100.0f);
    f->i_x1e4 = to_i16(I, 1e4f);
    f->mode = mode;
    f->flags = flags;
    f->crc = crc16_ccitt_false(((const uint8_t *)f) + 2, 21);   // bytes 2..22
}
