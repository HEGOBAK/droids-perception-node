#include "m6_main.h"

#include <stdio.h>
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m3/servo.h"
#include "../m4/vision.h"
#include "control.h"
#include "pan_imu.h"

void m6_run(void) 
{
	// B1: servo first (so its jump to 0° is not in the gyro bias), hold 1 s, then IMU
	esp_err_t result = servo_init(); // starts at 0° (1500 µs)
    if (result != ESP_OK) {
        printf("Servo setup failed: %s\n", esp_err_to_name(result));
        return;
    }
	printf("Servo ready, holding 0 deg for 1 s\n");
	vTaskDelay(pdMS_TO_TICKS(1000));

	printf("Start IMU\n");
	run_imu();

	// Start camera
	result = vision_init();
    if (result != ESP_OK) {
        printf("Camera setup failed: %s\n", esp_err_to_name(result));
        return;
    }
	printf("Camera ready\n");

	// Start control
	printf("Start control\n");
	run_control();
}