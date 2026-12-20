#include "pan_imu.h"

#include <stdio.h>
#include <stdint.h>
#include "esp_err.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "../m2/imu.h"
#include "../m2/i2c_bus.h"

#define PAN_AXIS gz						// the column that moved
#ifndef PAN_SIGN_VALUE
#define PAN_SIGN_VALUE -1.0f     // verified on the rig in M8: +15 deg left command read pan -27 with +1
#endif
// M8 rig check: +15 deg cmd (left; camera confirms it turned left) read pan -27 with +1, so the true sign is -1.
// +1 if pan went + on a LEFT turn, -1 if + on a RIGHT turn. The M8 build also passes -1 from CMakeLists.txt.
static const float PAN_SIGN = PAN_SIGN_VALUE;

// Set once by run_imu(), then read by the sensor task (locals would vanish when run_imu returns).
static i2c_master_dev_handle_t imu_device = NULL;
static gyro_bias_t gyro_bias = {0};

// Shared
static QueueHandle_t sensor_queue;
static bool sat_latch = false;


// Sensor task ------------------------------------------------------------------------------------------------------------------------------- //
static const unsigned SENSOR_PERIOD_MS = 10; // 100hz = 10 ms

static void sensor_task(void *argument) // priority 5
{
	// Integrate gz at the full read rate (~500 Hz: each I2C read blocks ~1.7 ms) and publish a packet every
	// SENSOR_PERIOD_MS. Integrating only at the 100 Hz publish rate point-samples the stick-slip rate spikes
	// of the turntable (30-66 deg/s lasting a few ms) and under-counted a 16 deg move as 12 deg (rig test).
	float pan = 0;
	float rate = 0;
	bool have = false;
	int64_t last_us = esp_timer_get_time();
	int64_t last_pub_us = last_us;

	while (1) {
		imu_reading_t reading;
		esp_err_t result = imu_read_corrected(imu_device, &gyro_bias, &reading);
		int64_t now_us = esp_timer_get_time();
		float dt = (now_us - last_us) / 1e6f;
		last_us = now_us;

		if (result == ESP_OK) {
			rate = PAN_SIGN * reading.PAN_AXIS;
			pan += rate * dt;
			have = true;
			if (reading.gz_sat) sat_latch = true;
		}

		if (now_us - last_pub_us >= SENSOR_PERIOD_MS * 1000LL) {
			last_pub_us = now_us;
			sensor_packet_t packet = {0};
			if (have) {
				packet = (sensor_packet_t){
					.rate_dps = rate,
					.pan_deg = pan,
					.pan_sat = sat_latch,
					.valid = (result == ESP_OK),
					.time_us = now_us,
				};
			}
			sat_latch = false;
			xQueueOverwrite(sensor_queue, &packet);
		}
		// the I2C read blocks, so this task yields on its own; a 1-tick delay every 100 reads keeps the idle task fed
		static int n = 0;
		if (++n % 100 == 0) vTaskDelay(1);
	}
}
// -------------------------------------------------------------------------------------------------------------------------------------------- //


// Get sensor packet -------------------------------------------------------------------------------------------------------------------------- //
BaseType_t get_sensor_packet(sensor_packet_t *packet)
{
	if (sensor_queue == NULL) {
		return pdFALSE;
	}
	return xQueuePeek(sensor_queue, packet, 0);
}
// -------------------------------------------------------------------------------------------------------------------------------------------- //


void run_imu(void)
{
    // The IMU can fail to answer on the first boot after a reset that hit mid-transfer: retry with a bus clear.
    i2c_master_bus_handle_t bus = NULL;
	esp_err_t result = ESP_FAIL;
	for (int attempt = 1; attempt <= 5; attempt++) {
		result = board_i2c_create(&bus);
		if (result == ESP_OK) {
			printf("Keep the rig still (~10 s bias measurement)\n");
			result = imu_init(bus, &imu_device, &gyro_bias);
			if (result == ESP_OK) break;
			i2c_del_master_bus(bus);
			bus = NULL;
		}
		printf("IMU attempt %d failed: %s\n", attempt, esp_err_to_name(result));
		vTaskDelay(pdMS_TO_TICKS(300));
	}
	if (result != ESP_OK) {
		printf("IMU init failed: %s\n", esp_err_to_name(result));
		return;
	}

	sensor_queue = xQueueCreate(1, sizeof(sensor_packet_t));    // mailbox of one slot
	if (sensor_queue == NULL) {
		printf("Failed to create sensor queue\n");
		return;
	}

	printf("IMU ready\n");
	xTaskCreate(sensor_task, "sensor", 4096, NULL, 5, NULL);
}
