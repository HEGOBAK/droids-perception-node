// Host-driven servo hold. Line commands on UART0: "A <deg>" (clamped +/-20), "R" (release: stop PWM), "?" status.
// Moves with a 20 deg/s slew. Prints  POS,t_ms,cmd,yaw,gz  at 5 Hz. Build: idf.py -B build_hold -DSERVO_HOLD=1 build
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "esp_timer.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m2/i2c_bus.h"
#include "../m2/imu.h"
#include "../m3/servo.h"

#define LIM 20.0f
#define SLEW_DPS 20.0f

static volatile float yaw_hi = 0, gz_latest = 0; static volatile int hi_n = 0;
static i2c_master_dev_handle_t g_dev; static gyro_bias_t g_bias;
static void hi_task(void *arg)   // ~333 Hz integration of the same corrected gz
{
    int64_t prev = esp_timer_get_time(); int n = 0;
    while (1) {
        imu_reading_t s = {0}; int64_t now = esp_timer_get_time();
        if (imu_read_corrected(g_dev, &g_bias, &s) == ESP_OK) { yaw_hi += s.gz * (now - prev) / 1e6f; gz_latest = s.gz; hi_n++; }
        prev = now;
        if (++n % 200 == 0) vTaskDelay(1);   // let idle task feed the watchdog; reads themselves block ~1.7 ms
    }
}

void app_main(void)
{
    if (servo_init() != ESP_OK) { printf("HOLD_ERR servo\n"); return; }
    vTaskDelay(pdMS_TO_TICKS(1000));
    i2c_master_bus_handle_t bus = NULL; i2c_master_dev_handle_t dev; gyro_bias_t bias;
    esp_err_t r = board_i2c_create(&bus);
    if (r == ESP_OK) r = imu_init(bus, &dev, &bias);
    printf("HOLD_INFO imu=%s bias_gz=%.3f ready: commands 'A <deg>' 'R' (keep still 3 s was needed for bias)\n", esp_err_to_name(r), bias.gz);
    if (r != ESP_OK) while (1) vTaskDelay(pdMS_TO_TICKS(1000));
    g_dev = dev; g_bias = bias; xTaskCreate(hi_task, "hi", 4096, NULL, 3, NULL);
    float cmd = 0, target = 0, yaw = 0; int released = 0, n = 0; char line[48]; int ll = 0;
    int64_t t0 = esp_timer_get_time(), prev = t0;
    while (1) {
        int ch;
        while ((ch = getchar()) != EOF) {
            if (ch == '\n' || ch == '\r') {
                line[ll] = 0; ll = 0;
                if (line[0] == 'A') { float a = strtof(line + 1, NULL); target = fmaxf(-LIM, fminf(LIM, a)); released = 0;
                    printf("HOLD_ACK target=%.1f\n", target); }
                else if (line[0] == 'R') { gpio_reset_pin(14); released = 1; printf("HOLD_ACK released\n"); }
            } else if (ll < 46) line[ll++] = ch;
        }
        float st = SLEW_DPS * 0.02f, d = target - cmd;
        if (fabsf(d) > 0.01f) cmd += (fabsf(d) <= st) ? d : copysignf(st, d);
        if (!released) servo_set_angle_deg(cmd);
        imu_reading_t s = {0}; s.gz = gz_latest; int64_t now = esp_timer_get_time();
        yaw += s.gz * (now - prev) / 1e6f;   // point-sampled at 50 Hz, like the old integrator
        prev = now;
        ++n;
        printf("POS,%lld,%.2f,%.2f,%.2f,%.2f%s\n", (long long)((now - t0) / 1000), cmd, yaw, s.gz, yaw_hi, released ? ",REL" : "");
        if (n % 250 == 0) { printf("HI_RATE %d reads/5s\n", hi_n); hi_n = 0; }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
