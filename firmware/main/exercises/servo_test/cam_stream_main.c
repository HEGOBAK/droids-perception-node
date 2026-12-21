// M14 gate 1: stream RAW camera frames (160x120 RGB565, no JPEG) over USB-serial-JTAG with per-frame
// timestamp + sensor exposure/gain registers. Servo is never initialised (pan stays limp/still).
// Build: idf.py -B build_m14cap -DCAM_STREAM=1 build
// Serial commands (1 byte): 'a' = auto exposure (default), 'm' = manual exposure, '+' / '-' = manual exposure x2 / /2.
// Packet: "FRM1" | seq u32 | t_us u64 | w u16 | h u16 | exp20 u32 | gain u16 | vts u16 | hts u16 | mode u8 | pad u8 | sum32 u32 | payload
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_camera.h"
#include "driver/usb_serial_jtag.h"
#include "../m4/vision.h"

static sensor_t *S;
static int manual = 0;
static uint32_t man_exp = 0x0200;     // exposure in 1/16-line units written to 0x3500..2 (>>4 = lines)

static int rd(int reg) { return S->get_reg(S, reg, 0xFF); }
static void wr(int reg, int v) { S->set_reg(S, reg, 0xFF, v); }

static void set_exposure_manual(uint32_t e)
{
    wr(0x3503, 0x03);                         // manual AEC + manual AGC
    wr(0x3500, (e >> 16) & 0x0F);
    wr(0x3501, (e >> 8) & 0xFF);
    wr(0x3502, e & 0xFF);
}

static void send_all(const uint8_t *p, size_t n)
{
    while (n) {
        size_t k = n > 1024 ? 1024 : n;
        int w = usb_serial_jtag_write_bytes(p, k, pdMS_TO_TICKS(2000));
        if (w <= 0) return;
        p += w; n -= w;
    }
}

void app_main(void)
{
    esp_task_wdt_delete(xTaskGetIdleTaskHandleForCore(0));
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    cfg.tx_buffer_size = 4096; cfg.rx_buffer_size = 256;
    usb_serial_jtag_driver_install(&cfg);
    if (vision_init() != ESP_OK) { printf("CAM_ERR init\n"); return; }
    S = esp_camera_sensor_get();
    vTaskDelay(pdMS_TO_TICKS(2000));
    uint32_t seq = 0;
    while (1) {
        uint8_t c;
        while (usb_serial_jtag_read_bytes(&c, 1, 0) == 1) {
            if (c == 'a') { manual = 0; wr(0x3503, 0x00); }
            else if (c == 'm') { manual = 1; set_exposure_manual(man_exp); }
            else if (c == '+' && man_exp < 0x4000) { man_exp *= 2; manual = 1; set_exposure_manual(man_exp); }
            else if (c == '-' && man_exp > 0x20) { man_exp /= 2; manual = 1; set_exposure_manual(man_exp); }
        }
        camera_fb_t *fb = esp_camera_fb_get();
        if (!fb) continue;
        int64_t t = esp_timer_get_time();
        uint32_t exp20 = ((rd(0x3500) & 0x0F) << 16) | (rd(0x3501) << 8) | rd(0x3502);
        uint16_t gain = (rd(0x350A) << 8) | rd(0x350B);
        uint16_t vts = (rd(0x380E) << 8) | rd(0x380F);
        uint16_t hts = (rd(0x380C) << 8) | rd(0x380D);
        uint32_t sum = 0;
        for (size_t i = 0; i < fb->len; i++) sum += fb->buf[i];
        uint8_t h[40] = {'F','R','M','1'};
        uint16_t w = fb->width, hh = fb->height; uint8_t mode = manual, pad = 0;
        memcpy(h + 4, &seq, 4); memcpy(h + 8, &t, 8); memcpy(h + 16, &w, 2); memcpy(h + 18, &hh, 2);
        memcpy(h + 20, &exp20, 4); memcpy(h + 24, &gain, 2); memcpy(h + 26, &vts, 2); memcpy(h + 28, &hts, 2);
        h[30] = mode; h[31] = pad; memcpy(h + 32, &sum, 4); uint32_t len = fb->len; memcpy(h + 36, &len, 4);
        send_all(h, 40);
        send_all(fb->buf, fb->len);
        esp_camera_fb_return(fb);
        seq++;
    }
}
