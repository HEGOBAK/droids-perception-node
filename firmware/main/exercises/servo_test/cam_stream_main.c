// M14 gate 1: stream RAW camera frames (160x120 RGB565, no JPEG) over USB-serial-JTAG with per-frame
// timestamp + sensor exposure/gain registers. Servo is never initialised (pan stays limp/still).
// Build: idf.py -B build_m14cap -DCAM_STREAM=1 build
// Default auto exposure; -DCAM_MANUAL_EXP=<n> fixes it (n in 1/16 line units) for the causal test.
// (text packets: header line, 120 hex rows, FEND) old binary note: "FRM1" | seq u32 | t_us u64 | w u16 | h u16 | exp20 u32 | gain u16 | vts u16 | hts u16 | mode u8 | pad u8 | sum32 u32 | payload
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_camera.h"
#include "driver/uart.h"
#include "../m4/vision.h"

static sensor_t *S;
static int manual = 0;

static int rd(int reg) { return S->get_reg(S, reg, 0xFF); }
static void wr(int reg, int v) { S->set_reg(S, reg, 0xFF, v); }

static void set_exposure_manual(uint32_t e)
{
    wr(0x3503, 0x03);                         // manual AEC + manual AGC
    wr(0x3500, (e >> 16) & 0x0F);
    wr(0x3501, (e >> 8) & 0xFF);
    wr(0x3502, e & 0xFF);
}

void app_main(void)
{
    // UART0 pins are not wired to the Mac; the USB-serial-JTAG console mirrors printf but blocks at UART speed -> speed UART0 up (boot logs stay 115200)
    uart_set_baudrate(UART_NUM_0, 4000000);
    // idle-task WDT left alone (deleting it floods the console with task_wdt errors); the loop yields below
    if (vision_init() != ESP_OK) { printf("CAM_ERR init\n"); return; }
    S = esp_camera_sensor_get();
    vTaskDelay(pdMS_TO_TICKS(2000));
#ifdef CAM_MANUAL_EXP
    manual = 1; set_exposure_manual(CAM_MANUAL_EXP);   // causal test build: fixed exposure (1/16-line units)
#endif
    uint32_t seq = 0;
    while (1) {
        camera_fb_t *fb = esp_camera_fb_get();
        if (!fb) { printf("fb NULL\n"); continue; }
        int64_t t = esp_timer_get_time();
        uint32_t exp20 = ((rd(0x3500) & 0x0F) << 16) | (rd(0x3501) << 8) | rd(0x3502);
        uint16_t gain = (rd(0x350A) << 8) | rd(0x350B);
        uint16_t vts = (rd(0x380E) << 8) | rd(0x380F);
        uint16_t hts = (rd(0x380C) << 8) | rd(0x380D);
        uint32_t sum = 0;
        for (size_t i = 0; i < fb->len; i++) sum += fb->buf[i];
        static const char HEX[] = "0123456789ABCDEF";
        char line[640 + 2];
        printf("FRM1 %u %lld %u %u %u %u %u %u %d %u\n", (unsigned)seq, (long long)t, (unsigned)fb->width, (unsigned)fb->height,
               (unsigned)exp20, (unsigned)gain, (unsigned)vts, (unsigned)hts, manual, (unsigned)sum);
        for (int y = 0; y < fb->height; y++) {
            int n = 0;
            for (int x = 0; x < fb->width * 2; x++) { uint8_t b = fb->buf[y * fb->width * 2 + x]; line[n++] = HEX[b >> 4]; line[n++] = HEX[b & 15]; }
            line[n++] = '\n'; line[n] = 0;
            fputs(line, stdout);
        }
        printf("FEND\n");
        esp_camera_fb_return(fb);
        seq++;
        vTaskDelay(1);
    }
}
