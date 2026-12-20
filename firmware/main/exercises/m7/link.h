#pragma once
// M7 link: one low-priority writer task owns the port. Nothing here ever blocks the caller.
#include <stdbool.h>
#include <stdint.h>
#include "telemetry.h"

#define LINK_UART0 0
#define LINK_USB_SERIAL_JTAG 1
#define LINK_PORT LINK_UART0          // U0: idVendor 6790 (0x1A86, CH343) -> UART0

void link_init(void);                                 // driver, queue, writer task, ESP_LOG -> TEXT frames
bool link_send_sample(const telemetry_frame_t *f);    // false = dropped (queue full)
bool link_send_text(const char *text);
bool link_send_obs(uint16_t seq, uint32_t t_us, const float *obs, int n, float residual, uint8_t flags);   // M11 OBS frame 0x13, n <= 12
bool link_send_textf(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
bool link_take_drop_flag(void);                       // true once after any drop: set FLAG_DROPPED on the next frame
unsigned link_drop_total(void);
