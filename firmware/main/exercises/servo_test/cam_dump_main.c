// Camera frame dump for the screen setup guide (host/rig_guide.py). Never touches the servo.
// Every ~1.2 s: one detection; if the red dot is valid the whole frame + mask is dumped (FRAME_BEGIN..FRAME_END),
// otherwise "NODOT <reason> red=<n> blobs=<n>". Build: idf.py -B build_cam -DCAM_DUMP=1 build
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_task_wdt.h"
#include "../m4/vision.h"
#include "../m3/servo.h"
#ifndef CAM_SERVO_US
#define CAM_SERVO_US 1500
#endif

void app_main(void)
{
    esp_task_wdt_delete(xTaskGetIdleTaskHandleForCore(0));   // the frame dump hogs core 0 for ~1 s
    if (servo_init() == ESP_OK) servo_set_pulse_us(CAM_SERVO_US);   // hold the servo at a fixed pulse (default centre)
    if (vision_init() != ESP_OK) { printf("CAM_ERR init\n"); return; }
    vTaskDelay(pdMS_TO_TICKS(2000));   // auto exposure settles
    while (1) {
        vision_result_t r;
        if (vision_process(&r, false, true) == ESP_OK) {
            if (!r.valid) printf("NODOT %s red=%u blobs=%d\n", r.reason, (unsigned)r.red_pixels, r.blobs);
        } else printf("CAM_ERR capture\n");
        vTaskDelay(pdMS_TO_TICKS(1200));
    }
}
