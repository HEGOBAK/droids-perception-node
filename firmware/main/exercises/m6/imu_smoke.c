#include <stdio.h>
#include <math.h>
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m2/i2c_bus.h"
#include "../m2/imu.h"

// TEMPORARY IMU smoke test: probe, WHO_AM_I, bias, then 10 s stationary gz stats.
void imu_smoke_run(void)
{
    printf("SMOKE press and hold the IMU still now; starting in 15 s\n");
    vTaskDelay(pdMS_TO_TICKS(15000));
    i2c_master_bus_handle_t bus = NULL;
    esp_err_t r = board_i2c_create(&bus);
    printf("SMOKE bus=%s\n", esp_err_to_name(r));
    if (r != ESP_OK) goto done;
    i2c_master_dev_handle_t dev = NULL;
    gyro_bias_t b = {0};
    r = imu_init(bus, &dev, &b);
    printf("SMOKE init=%s bias gx=%.3f gy=%.3f gz=%.3f\n", esp_err_to_name(r), b.gx, b.gy, b.gz);
    if (r != ESP_OK) goto done;
    vTaskDelay(pdMS_TO_TICKS(500));
    double sum = 0, sum2 = 0, yaw = 0, ax = 0, ay = 0, az = 0;
    int n = 0, fails = 0;
    int64_t t0 = esp_timer_get_time(), prev = t0;
    while (esp_timer_get_time() - t0 < 10000000) {
        imu_reading_t s;
        if (imu_read_corrected(dev, &b, &s) != ESP_OK) { fails++; vTaskDelay(pdMS_TO_TICKS(10)); continue; }
        int64_t now = esp_timer_get_time();
        yaw += s.gz * (now - prev) / 1e6;
        prev = now;
        sum += s.gz; sum2 += (double)s.gz * s.gz; ax += s.ax; ay += s.ay; az += s.az; n++;
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    double mean = sum / n, sd = sqrt(fmax(0, sum2 / n - mean * mean));
    printf("SMOKE n=%d fails=%d gz_mean=%.4f gz_std=%.4f yaw_drift10s=%.3f acc=%.3f,%.3f,%.3f\n",
           n, fails, mean, sd, yaw, ax / n, ay / n, az / n);
done:
    while (1) { printf("SMOKE done\n"); vTaskDelay(pdMS_TO_TICKS(2000)); }
}
