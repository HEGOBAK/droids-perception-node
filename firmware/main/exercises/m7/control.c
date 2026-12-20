#include "control.h"

#include <math.h>
#include <stdbool.h>
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "../m3/servo.h"
#include "../m4/vision.h"
#include "commands.h"
#include "link.h"
#include "pan_imu.h"
#include "telemetry.h"

// M7 = M6 control + binary telemetry. Control never waits for the port.
static const char *TAG = "control";
static const uint64_t CONTROL_RATE = 20000; // micro seconds

static QueueHandle_t observation_queue;          // 1 slot: always the latest result
static TaskHandle_t control_task_handle = NULL;
static bool s_with_servo = true;

// Perception task ------------------------------------------------------------------------------------------------------------------------ //
static const unsigned PERCEPTION_PERIOD_MS = 100;

static void perception_task(void *arg)  // priority 4
{
    TickType_t last_wake = xTaskGetTickCount();
    while (1) {
        vision_result_t result;
        if (vision_process(&result, false, false) == ESP_OK) {
            xQueueOverwrite(observation_queue, &result);
        } else {
            ESP_LOGW(TAG, "Capture failed");
        }
        xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(PERCEPTION_PERIOD_MS));
    }
}

// Control task ------------------------------------------------------------------------------------------------------------------------------- //
// Re-tuned (M7 re-tune, host/m7_retune_sim.py): loop = camera L0 65 ms + frame hold 135 ms + servo dead time 66 ms,
// step gain ~0.93, deadband ~1 deg, half-FOV 22.3 deg. KP/KI are deg of command per unit e (e = 1 is 22.3 deg).
static const float KP = 15;
static const float KI = 120;
static const float LIMIT_DEG = 20;          // rig limit (was 45): turntable stalls/sticks outside +-20 on this servo
static const float BASE_EST_MAX_DEG = 10;   // base-twist estimate is bounded
static const float BASE_EST_DECAY = 0.97f;  // per tick, when it is not being updated (about 0.6 s time constant)
static const int STALL_TICKS = 50;          // 1 s at the limit with no pan motion = stalled
static const float MAX_STEP_DEG = 3.0;
static const int64_t OBSERVATION_STALE_LIMIT_US = 200000;
static const int64_t SENSOR_STALE_LIMIT_US = 30000;
static const int64_t LOST_TARGET_LIMIT_US = 2000000;
static const signed SIGN = -1;
// Off on this rig: the IMU sits on the turntable the servo itself drives, so pan - last_theta is the servo's own error,
// not a base twist. With the correct pan sign it is an integrator (gain 1 per tick) behind 66 ms dead time and limit-cycles
// (M8 saw pan wander 0..22 deg; the model shows span 36 deg). Turn on only when the base can move independently.
static const bool STABILIZE = false;
static const int CENTRE_HOLD_TICKS = 75;   // 1.5 s at centre pulse before pan is zeroed and tracking starts
// The horn sits ~15 deg off on this rig: 1500 us points -15 on the base scale (camera sees the screen 16 deg off).
// Fixed correction, in us, found with the camera (dot centred at cx 79); the TRIM command adds a fine adjustment on top.
static const int HORN_OFFSET_US = 153;
static const int MIN_PULSE_US = 1050;
static const int MAX_PULSE_US = 1950;

static float clamp(float track, float min_deg, float max_deg, bool *clamped)
{
    if (track < min_deg) { *clamped = true; return min_deg; }
    if (track > max_deg) { *clamped = true; return max_deg; }
    return track;
}

static void control_timer_callback(void *argument)
{
    xTaskNotifyGive(control_task_handle);
}

void control_task(void *argument)   // priority 6
{
    float last_theta = 0, theta_track = 0, base_est = 0, pan = 0, pan_rate = 0;
    int stall_count = 0;
    bool stalled = false;
    float pan_ref = -100000000;
    float I = 0;
    int64_t now_us;
    int64_t last_us = esp_timer_get_time();
    int64_t last_target_us = 0;
    float dt;
    unsigned tick = 0;
    float sum_dt = 0, max_dt = 0;
    int late = 0, send_drops = 0;
    uint8_t mode = MODE_PID;     // PRED / RL are accepted but behave as PI until M9 / M11
    int trim_us = 0;
    bool zero_requested = false;
    int centre_ticks = 0;

    while (1) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        now_us = esp_timer_get_time();
        dt = (now_us - last_us) / 1e6f;
        last_us = now_us;

        // ZERO after the servo has centred: hold the centre pulse first, then take pan_ref.
        if (centre_ticks < CENTRE_HOLD_TICKS && ++centre_ticks == CENTRE_HOLD_TICKS) zero_requested = true;
        bool centring = centre_ticks < CENTRE_HOLD_TICKS;

        command_t cmd;
        while (commands_receive(&cmd)) {
            if (cmd.type == CMD_MODE) { mode = (uint8_t)cmd.value; stalled = false; stall_count = 0; }
            else if (cmd.type == CMD_TRIM) trim_us = cmd.value;
            else if (cmd.type == CMD_ZERO) { zero_requested = true; stalled = false; stall_count = 0; base_est = 0; }
        }

        float theta = 0, e = 0;
        bool clamped = false;

        sensor_packet_t imu_packet = {0};
        bool pan_fresh = false;
        if (get_sensor_packet(&imu_packet) == pdTRUE) {
            pan_fresh = imu_packet.valid && (now_us - imu_packet.time_us) < SENSOR_STALE_LIMIT_US;
            if (pan_fresh && zero_requested && !centring) {
                pan_ref = imu_packet.pan_deg;           // ZERO: pan = 0 now
                zero_requested = false;
            }
            if (pan_fresh && pan_ref != -100000000) pan = imu_packet.pan_deg - pan_ref;
            // Base-twist estimate: only while the target is (recently) valid, bounded, otherwise it decays to 0.
            // Unbounded, pan - last_theta integrates any pan offset into theta and ran to the limit with no target.
            if (STABILIZE && pan_fresh && (now_us - last_target_us) < LOST_TARGET_LIMIT_US) {
                float be = pan - last_theta;
                base_est = be < -BASE_EST_MAX_DEG ? -BASE_EST_MAX_DEG : (be > BASE_EST_MAX_DEG ? BASE_EST_MAX_DEG : be);
            } else {
                base_est *= BASE_EST_DECAY;
            }
            pan_rate = imu_packet.rate_dps;
        }

        vision_result_t latest = {0};
        bool have_obs = false, observation_fresh = false;
        if (observation_queue && xQueuePeek(observation_queue, &latest, 0) == pdTRUE) {
            have_obs = true;
            observation_fresh = latest.valid && (now_us - latest.capture_us) < OBSERVATION_STALE_LIMIT_US;
            if (observation_fresh) {
                last_target_us = now_us;
                e = (latest.cx - 79.5f) / 79.5f;
                float I_try = I + e * dt;
                float u = KP * e + KI * I_try;
                if (fabsf(u) < LIMIT_DEG) I = I_try;
                theta_track = SIGN * (KP * e + KI * I);
            } else if (now_us - last_target_us > LOST_TARGET_LIMIT_US) {
                I = 0;
            }
        }

        if (centring) { theta_track = 0; I = 0; base_est = 0; }
        theta = clamp(theta_track - base_est, -LIMIT_DEG, +LIMIT_DEG, &clamped);
        // Stall guard: at the limit for 1 s while the pan is not moving -> stop driving (theta 0) until ZERO / MODE.
        if (fabsf(theta) >= LIMIT_DEG - 0.5f && fabsf(pan_rate) < 3.0f) stall_count++; else stall_count = 0;
        if (stall_count >= STALL_TICKS && !stalled) { stalled = true; ESP_LOGW(TAG, "STALL at %.1f deg: holding 0 until ZERO/MODE", theta); }
        if (stalled) { theta = 0; theta_track = 0; I = 0; base_est = 0; }
        theta = clamp(theta, last_theta - MAX_STEP_DEG, last_theta + MAX_STEP_DEG, &clamped);
        int pulse_us = (int)servo_angle_to_us(theta) + HORN_OFFSET_US + trim_us;
        pulse_us = (int)clamp((float)pulse_us, (float)MIN_PULSE_US, (float)MAX_PULSE_US, &clamped);
        if (s_with_servo) servo_set_pulse_us((uint32_t)pulse_us);

        last_theta = theta;
        tick++;

        sum_dt += dt;
        if (dt > max_dt) max_dt = dt;
        if (dt > 0.025f) late++;

        // Telemetry: build the frame, hand it over with timeout 0
        uint8_t flags = 0;
        if (observation_fresh) flags |= FLAG_TARGET_FRESH;
        if (clamped) flags |= FLAG_CLAMPED;
        if (pan_fresh) flags |= FLAG_PAN_VALID;
        if (pan_fresh && imu_packet.pan_sat) flags |= FLAG_PAN_SAT;
        if (link_take_drop_flag()) flags |= FLAG_DROPPED;
        float age_ms = have_obs ? (now_us - latest.capture_us) / 1000.0f : 65535.0f;
        if (age_ms > 65534.0f) age_ms = 65535.0f;
        uint8_t mode_wire = (mode == 1) ? MODE_RL : (mode == 2) ? MODE_PRED : MODE_PID;
        telemetry_frame_t f;
        telemetry_fill(&f, (uint16_t)tick, (uint32_t)now_us, latest.cx, have_obs && latest.valid,
                       (uint16_t)age_ms, e, theta, pan, I, mode_wire, flags);
        if (!link_send_sample(&f)) send_drops++;

        if (tick % 250 == 0) {
            link_send_textf("TIMING,%u,%.2f,%.2f,%d,%d", tick, sum_dt / 250.0f * 1000.0f, max_dt * 1000.0f,
                            late, send_drops);
            sum_dt = 0; max_dt = 0; late = 0; send_drops = 0;
        }
    }
}

void run_control(bool with_camera, bool with_servo)
{
    s_with_servo = with_servo;
    if (with_camera) {
        observation_queue = xQueueCreate(1, sizeof(vision_result_t));
        if (observation_queue == NULL) { ESP_LOGE(TAG, "result queue failed"); return; }
    }
    if (xTaskCreate(control_task, "control", 4096, NULL, 6, &control_task_handle) != pdPASS) {
        ESP_LOGE(TAG, "control task failed");
        return;
    }
    if (with_camera && xTaskCreate(perception_task, "perception", 8192, NULL, 4, NULL) != pdPASS) {
        ESP_LOGE(TAG, "perception task failed");
        return;
    }

    esp_timer_create_args_t timer_args = {
        .callback = control_timer_callback,
        .arg = NULL,
        .dispatch_method = ESP_TIMER_TASK,
        .name = "control_timer",
    };
    esp_timer_handle_t control_timer = NULL;
    if (esp_timer_create(&timer_args, &control_timer) != ESP_OK ||
        esp_timer_start_periodic(control_timer, CONTROL_RATE) != ESP_OK) {
        ESP_LOGE(TAG, "control timer failed");
    }
}
