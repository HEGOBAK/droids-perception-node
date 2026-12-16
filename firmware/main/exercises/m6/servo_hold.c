#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "../m3/servo.h"

// Servo centring helper: holds 1500 us on GPIO14 so the horn can be fitted.
void servo_hold_run(void)
{
    printf("servo_hold: starting\n");
    servo_init();
    while (1) {
        printf("hold 1500us\n");
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
