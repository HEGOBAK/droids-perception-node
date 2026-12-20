#pragma once
#include <stdbool.h>

// Creates the queues, the control (+ perception when a camera is present) tasks and the 50 Hz timer.
// with_servo=false: control still ticks and streams frames but never touches the servo.
void run_control(bool with_camera, bool with_servo);
