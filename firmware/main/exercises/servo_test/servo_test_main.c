// Servo + IMU bench test. Build: idf.py -B build_servo -DSERVO_TEST=1 build
// Boot: servo centres (1500 us) 1 s, IMU init+bias (hold still), 6 s countdown, then a scripted
// profile within +/-40 deg (firmware clamp is +/-45). Prints:  SWT,t_ms,cmd_deg,yaw_deg,gz_dps,fails
#include <stdio.h>
#include <math.h>
#include "esp_timer.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m2/i2c_bus.h"
#include "../m2/imu.h"
#include "../m2/imu_tilt.h"
#include "../m3/servo.h"

#define RAMP_DPS 20.0f   // slew limit for steps (gentle on USB power)

typedef struct { float target; float hold_s; } step_t;
static const step_t STEPS[] = {
    {0, 10.0f}, {20, 1.5f}, {0, 10.0f}, {-20, 1.5f}, {0, 10.0f}, {20, 1.5f}, {0, 10.0f}, {-20, 1.5f}, {0, 10.0f}, {20, 1.5f}, {0, 10.0f}, {-20, 1.5f}, {0, 10.0f},
};
#define SINE_AMP 30.0f
#define SINE_HZ 0.25f
#define SINE_CYCLES 0

static i2c_master_dev_handle_t dev;
static gyro_bias_t bias;
static float cmd = 0, yaw = 0;
static int fails = 0;
static int64_t t0, prev_us;

#define WIN 50
static float cmd_hist[WIN], yaw_hist[WIN]; static int hist_n = 0, hist_i = 0;
static void stall_check(void)
{   // yaw has opposite sign to cmd on this rig; expect ~0.8 deg of yaw per deg of cmd
    cmd_hist[hist_i] = cmd; yaw_hist[hist_i] = yaw; hist_i = (hist_i + 1) % WIN; if (hist_n < WIN) hist_n++;
    if (hist_n < WIN) return;
    float dc = cmd - cmd_hist[hist_i], dy = -(yaw - yaw_hist[hist_i]);   // oldest sample is at hist_i
    if (fabsf(dc) > 12.0f && dy / dc < 0.25f) {
        gpio_reset_pin(14);                                        // stop PWM: servo goes limp
        printf("SWT_STALL t=%lld cmd=%.2f dc=%.2f dyaw=%.2f -> servo released\n", (long long)((esp_timer_get_time() - t0) / 1000), cmd, dc, dy);
        printf("SWT_END fails=%d stalled=1\n", fails);
        while (1) vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

static void tick(float new_cmd)   // one 20 ms control frame: move servo, read IMU, log
{
    cmd = new_cmd;
    servo_set_angle_deg(cmd);
    imu_reading_t s = {0};
    int64_t now = esp_timer_get_time();
    if (imu_read_corrected(dev, &bias, &s) != ESP_OK) fails++;
    else yaw += s.gz * (now - prev_us) / 1e6f;
    prev_us = now;
    stall_check();
    printf("SWT,%lld,%.2f,%.2f,%.2f,%d\n", (long long)((now - t0) / 1000), cmd, yaw, s.gz, fails);
    printf("ACC,%lld,%.4f,%.4f,%.4f\n", (long long)((now - t0) / 1000), s.ax, s.ay, s.az);
    vTaskDelay(pdMS_TO_TICKS(20));
}

void app_main(void)
{
    if (servo_init() != ESP_OK) { printf("SWT_ERR servo_init\n"); return; }
    printf("SWT_INFO servo centred; keep turntable still for IMU bias\n");
    vTaskDelay(pdMS_TO_TICKS(1000));
    i2c_master_bus_handle_t bus = NULL;
    esp_err_t r = board_i2c_create(&bus);
    if (r == ESP_OK) r = imu_init(bus, &dev, &bias);
    printf("SWT_INFO imu_init=%s bias_gz=%.3f\n", esp_err_to_name(r), bias.gz);
    if (r != ESP_OK) { printf("SWT_ERR imu\n"); while (1) vTaskDelay(pdMS_TO_TICKS(1000)); }
    for (int i = 6; i > 0; i--) { printf("SWT_INFO servo moves in %d s\n", i); vTaskDelay(pdMS_TO_TICKS(1000)); }
    t0 = prev_us = esp_timer_get_time();
    printf("SWT_START\n");
    float c = 0;
    for (size_t i = 0; i < sizeof(STEPS) / sizeof(STEPS[0]); i++) {
        printf("SWT_STEP %d target=%.0f\n", (int)i, STEPS[i].target);
        while (fabsf(STEPS[i].target - c) > 0.01f) {    // ramp
            float d = STEPS[i].target - c, st = RAMP_DPS * 0.02f;
            c += (fabsf(d) <= st) ? d : copysignf(st, d);
            tick(c);
        }
        for (int k = 0; k < (int)(STEPS[i].hold_s / 0.02f); k++) tick(c);
    }
    int n = (int)(SINE_CYCLES / SINE_HZ / 0.02f);
    for (int k = 0; k < n; k++) tick(SINE_AMP * sinf(2 * (float)M_PI * SINE_HZ * k * 0.02f));
    for (int k = 0; k < 100; k++) tick(0);
    printf("SWT_END fails=%d\n", fails);
    while (1) { tick(0); vTaskDelay(pdMS_TO_TICKS(480)); }
}
