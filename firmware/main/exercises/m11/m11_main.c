#include "m11_main.h"

#include <string.h>
#include "esp_err.h"
#include "esp_log.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m3/servo.h"
#include "../m8/vision.h"
#include "commands.h"
#include "control.h"
#include "../m7/link.h"
#include "../m7/pan_imu.h"
#include "../m7/telemetry.h"
#include "policy.h"

static const char *TAG = "m11";

// U5 golden frame (docs/PROTOCOL.md)
static const uint8_t GOLDEN[25] = {
    0xa5, 0x5a, 0x11, 0x07, 0x00, 0x40, 0xe2, 0x01, 0x00, 0x2d, 0x03, 0x8e, 0x00, 0xe2, 0x00,
    0xbb, 0xfe, 0xdd, 0xfe, 0x7b, 0x00, 0x01, 0x05, 0xc4, 0x83,
};

void m11_run(void)
{
    link_init();         // from here on, ESP_LOG becomes TEXT frames; never printf
    commands_init();

    // A brownout or watchdog reset in the middle of a TEST log invalidates it. The host counts these lines.
    link_send_textf("RESET_REASON,%d", (int)esp_reset_reason());

    uint16_t crc = crc16_ccitt_false((const uint8_t *)"123456789", 9);
    telemetry_frame_t g;
    telemetry_fill(&g, 7, 123456, 81.3f, true, 142, 0.0226f, -3.25f, -2.91f, 0.0123f, MODE_RL,
                   FLAG_TARGET_FRESH | FLAG_PAN_VALID);
    bool golden_ok = memcmp(&g, GOLDEN, sizeof(GOLDEN)) == 0;
    link_send_textf("SELFTEST crc16=0x%04X golden=%s size=%u", crc, golden_ok ? "OK" : "BAD",
                    (unsigned)sizeof(g));
    link_send_sample(&g);

    bool servo_ok = servo_init() == ESP_OK;
    if (servo_ok) vTaskDelay(pdMS_TO_TICKS(1000));      // hold 0 deg before the IMU bias
    else ESP_LOGW(TAG, "servo init failed");
    run_imu();                                           // logs and returns if no IMU
    bool cam_ok = vision_init() == ESP_OK;
    if (!cam_ok) ESP_LOGW(TAG, "camera init failed");
    float st = policy_self_test();     // R2: C forward pass vs the numpy outputs in the header
    link_send_textf("POLICY_SELFTEST %s max_diff %.6f id %08lx", (st >= 0 && st < 0.001f) ? "PASS" : "FAIL", (double)st, (unsigned long)POLICY_ID);
    link_send_textf("HW servo=%d camera=%d", servo_ok, cam_ok);
#ifdef M11_SERVO_OFF
    if (servo_ok) servo_release();                       // rig parked: no pulses at all
    run_control(cam_ok, false);
#else
    run_control(cam_ok, servo_ok);
#endif
}

void app_main(void)
{
    m11_run();
}
