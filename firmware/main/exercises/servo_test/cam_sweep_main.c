// Camera + servo + IMU sweep to calibrate the camera's focal length without a ruler (host/calib_fov.py).
// Moves the servo slowly through a list of pulses; at each stop prints  SWEEP_POS,<pulse>,<yaw_hi_deg>  and dumps a frame.
// All pulses stay within +-130 us of the centre (about +-10 deg). Build: idf.py -B build_sweep -DCAM_SWEEP=1 build
#include <stdio.h>
#include <math.h>
#include "esp_timer.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m2/i2c_bus.h"
#include "../m2/imu.h"
#include "../m3/servo.h"
#include "../m4/vision.h"

#define CENTRE_US 1653
static volatile float yaw_hi = 0;
static i2c_master_dev_handle_t g_dev; static gyro_bias_t g_bias;

static void hi_task(void *arg)
{
    int64_t prev = esp_timer_get_time(); int n = 0;
    while (1) {
        imu_reading_t s = {0}; int64_t now = esp_timer_get_time();
        if (imu_read_corrected(g_dev, &g_bias, &s) == ESP_OK) yaw_hi += s.gz * (now - prev) / 1e6f;
        prev = now;
        if (++n % 200 == 0) vTaskDelay(1);
    }
}

static void goto_us(int *cur, int target)
{
    while (*cur != target) {
        int d = target - *cur; *cur += (abs(d) <= 4) ? d : (d > 0 ? 4 : -4);
        servo_set_pulse_us(*cur);
        vTaskDelay(2);   // 20 ms
    }
}

void app_main(void)
{
    esp_task_wdt_delete(xTaskGetIdleTaskHandleForCore(0));
    i2c_master_bus_handle_t bus = NULL;
    if (board_i2c_create(&bus) != ESP_OK || imu_init(bus, &g_dev, &g_bias) != ESP_OK) { printf("SWEEP_ERR imu\n"); return; }
    if (vision_init() != ESP_OK) { printf("SWEEP_ERR cam\n"); return; }
    if (servo_init() != ESP_OK) { printf("SWEEP_ERR servo\n"); return; }
    servo_set_pulse_us(CENTRE_US);
    xTaskCreate(hi_task, "hi", 4096, NULL, 3, NULL);
    vTaskDelay(pdMS_TO_TICKS(2500));
    static const int seq[] = {1653, 1573, 1523, 1573, 1653, 1733, 1783, 1733, 1653};
    int cur = CENTRE_US;
    for (int rep = 0; rep < 1; rep++) {
        for (unsigned i = 0; i < sizeof(seq) / sizeof(seq[0]); i++) {
            goto_us(&cur, seq[i]);
            vTaskDelay(pdMS_TO_TICKS(1500));
            printf("SWEEP_POS,%d,%.2f\n", cur, yaw_hi);
            vision_result_t r;
            vision_process(&r, false, true);
            printf("SWEEP_DONE_POS\n");
        }
    }
    goto_us(&cur, CENTRE_US);
    printf("SWEEP_END\n");
    while (1) vTaskDelay(pdMS_TO_TICKS(1000));
}
