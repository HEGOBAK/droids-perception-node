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
#include "vision.h"
#include "commands.h"
#include "test_seq.h"
#include "../m7/link.h"
#include "../m7/pan_imu.h"
#include "../m7/telemetry.h"

// M8 = M7 control + open-loop TEST mode (tracker off, 100 Hz log) + camera stamp bookkeeping.
static const char *TAG = "control";
static const uint64_t CONTROL_RATE = 20000; // micro seconds
static const uint64_t TEST_RATE = 10000;    // TEST mode ticks (and logs) at 100 Hz = the IMU rate
static esp_timer_handle_t s_control_timer;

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
static const float KP = 10;
static const float KI = 10;
static const float LIMIT_DEG = 20;          // rig limit: turntable stalls/sticks outside +-20 on this servo
static const float BASE_EST_MAX_DEG = 10;
static const float BASE_EST_DECAY = 0.97f;
static const int STALL_TICKS = 50;          // 1 s at the limit with no pan motion = stalled
static const int HORN_OFFSET_US = 153;      // horn sits ~15 deg off on this rig (M7 rig setup)
static const float MAX_STEP_DEG = 3.0;
static const int64_t OBSERVATION_STALE_LIMIT_US = 200000;
static const int64_t SENSOR_STALE_LIMIT_US = 30000;
static const int64_t LOST_TARGET_LIMIT_US = 2000000;
static const signed SIGN = -1;
static const bool STABILIZE = true;
static const int MIN_PULSE_US = 1050;
static const int MAX_PULSE_US = 1950;
static const float SLEW_DEG_PER_S = 150.0f;   // = MAX_STEP_DEG per 20 ms tick
static const int64_t REPORT_PERIOD_US = 5000000;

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
    bool test_active = false;
    test_seq_t seq = {0};
    uint64_t period_us = CONTROL_RATE;
    uint32_t last_frame = 0;
    float fb_sum_ms = 0, fb_max_ms = 0;
    int fb_n = 0, ticks_window = 0;
    int64_t last_report_us = esp_timer_get_time();

    while (1) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        now_us = esp_timer_get_time();
        dt = (now_us - last_us) / 1e6f;
        last_us = now_us;

        command_t cmd;
        bool leave_test = false;
        while (commands_receive(&cmd)) {
            if (cmd.type == CMD_MODE) { mode = (uint8_t)cmd.value; leave_test = true; stalled = false; stall_count = 0; }
            else if (cmd.type == CMD_TRIM) trim_us = cmd.value;
            else if (cmd.type == CMD_ZERO) { zero_requested = true; stalled = false; stall_count = 0; base_est = 0; }
            else if (cmd.type == CMD_TEST_OFF) { mode = MODE_PID; leave_test = true; }
            else if (cmd.type == CMD_TEST) {
                test_seq_start(&seq, (test_kind_t)cmd.value, cmd.arg, cmd.dwell_ms, cmd.cycles);
                test_active = true;
                leave_test = false;
                I = 0;
                if (period_us != TEST_RATE) {
                    period_us = TEST_RATE;
                    esp_timer_restart(s_control_timer, period_us);
                }
            }
        }
        if (leave_test && test_active) {
            test_active = false;
            theta_track = last_theta;          // PI resumes from where the test left the servo (bumpless)
            I = 0;
            period_us = CONTROL_RATE;
            esp_timer_restart(s_control_timer, period_us);
        }

        base_est = 0;
        float theta = 0, e = 0;
        bool clamped = false;

        sensor_packet_t imu_packet = {0};
        bool pan_fresh = false;
        if (get_sensor_packet(&imu_packet) == pdTRUE) {
            pan_fresh = imu_packet.valid && (now_us - imu_packet.time_us) < SENSOR_STALE_LIMIT_US;
            if (pan_fresh && (zero_requested || pan_ref == -100000000)) {
                pan_ref = imu_packet.pan_deg;           // ZERO: pan = 0 now
                zero_requested = false;
            }
            if (pan_fresh) pan = imu_packet.pan_deg - pan_ref;
            if (STABILIZE && pan_fresh && !test_active && (now_us - last_target_us) < LOST_TARGET_LIMIT_US) {
                float be = pan - last_theta;
                base_est = be < -BASE_EST_MAX_DEG ? -BASE_EST_MAX_DEG : (be > BASE_EST_MAX_DEG ? BASE_EST_MAX_DEG : be);
            } else if (!test_active) {
                base_est *= BASE_EST_DECAY;
            }
            pan_rate = imu_packet.rate_dps;
        }

        vision_result_t latest = {0};
        bool have_obs = false, observation_fresh = false;
        if (observation_queue && xQueuePeek(observation_queue, &latest, 0) == pdTRUE) {
            have_obs = true;
            observation_fresh = latest.valid && (now_us - latest.capture_us) < OBSERVATION_STALE_LIMIT_US;
            if (latest.frame != last_frame) {                    // S0: how long the finished frame waited for fb_get
                last_frame = latest.frame;
                float w = (latest.fb_get_us - latest.capture_us) / 1000.0f;
                fb_sum_ms += w; fb_n++;
                if (w > fb_max_ms) fb_max_ms = w;
            }
            if (observation_fresh) e = (latest.cx - 79.5f) / 79.5f;
            if (test_active) {
                // tracker off: e is only logged
            } else if (observation_fresh) {
                last_target_us = now_us;
                float I_try = I + e * dt;
                float u = KP * e + KI * I_try;
                if (fabsf(u) < LIMIT_DEG) I = I_try;
                theta_track = SIGN * (KP * e + KI * I);
            } else if (now_us - last_target_us > LOST_TARGET_LIMIT_US) {
                I = 0;
            }
        }

        bool test_done = false;
        float theta_log;
        if (test_active) {
            float want = 0;
            bool slew = true;
            test_done = test_seq_tick(&seq, now_us, last_theta, &want, &slew);
            theta = clamp(want, -LIMIT_DEG, +LIMIT_DEG, &clamped);
            if (slew) {
                float max_step = SLEW_DEG_PER_S * (float)period_us / 1e6f;
                theta = clamp(theta, last_theta - max_step, last_theta + max_step, &clamped);
            }
        } else {
            theta = clamp(theta_track - base_est, -LIMIT_DEG, +LIMIT_DEG, &clamped);
            if (fabsf(theta) >= LIMIT_DEG - 0.5f && fabsf(pan_rate) < 3.0f) stall_count++; else stall_count = 0;
            if (stall_count >= STALL_TICKS && !stalled) { stalled = true; ESP_LOGW(TAG, "STALL at %.1f deg: holding 0 until ZERO/MODE", theta); }
            if (stalled) { theta = 0; theta_track = 0; I = 0; base_est = 0; }
            theta = clamp(theta, last_theta - MAX_STEP_DEG, last_theta + MAX_STEP_DEG, &clamped);
        }
        // 0.5 us servo resolution: a 0.25 deg stair is 3.125 us = 6 or 7 ticks. us/deg is read back from servo.c.
        const float us_per_deg = ((float)servo_angle_to_us(10.0f) - (float)servo_angle_to_us(-10.0f)) / 20.0f;
        const float neutral_us = (float)servo_angle_to_us(0.0f);
        float pulse_f = neutral_us + theta * us_per_deg + (float)(HORN_OFFSET_US + trim_us);
        pulse_f = clamp(pulse_f, (float)MIN_PULSE_US, (float)MAX_PULSE_US, &clamped);
        if (s_with_servo) { float got = servo_set_pulse_us_f(pulse_f); if (got > 0) pulse_f = got; }
        else pulse_f = floorf(pulse_f * 2.0f + 0.5f) / 2.0f;
        // What the servo really got (quantized), not the ideal angle.
        theta_log = test_active ? (pulse_f - (float)(trim_us + HORN_OFFSET_US) - neutral_us) / us_per_deg : theta;
        if (test_done) {
            const char *name = seq.kind == TEST_STEP ? "STEP" : "REV";
            link_send_textf("TEST %s DONE", name);
        }

        last_theta = theta;
        tick++;

        sum_dt += dt;
        ticks_window++;
        if (dt > max_dt) max_dt = dt;
        if (dt > 1.25f * (float)period_us / 1e6f) late++;

        // Telemetry: build the frame, hand it over with timeout 0
        uint8_t flags = 0;
        if (observation_fresh) flags |= FLAG_TARGET_FRESH;
        if (clamped) flags |= FLAG_CLAMPED;
        if (pan_fresh) flags |= FLAG_PAN_VALID;
        if (pan_fresh && imu_packet.pan_sat) flags |= FLAG_PAN_SAT;
        if (link_take_drop_flag()) flags |= FLAG_DROPPED;
        float age_ms = have_obs ? (now_us - latest.capture_us) / 1000.0f : 65535.0f;
        if (age_ms > 65534.0f) age_ms = 65535.0f;
        uint8_t mode_wire = test_active ? MODE_TEST : (mode == 1) ? MODE_RL : (mode == 2) ? MODE_PRED : MODE_PID;
        telemetry_frame_t f;
        telemetry_fill(&f, (uint16_t)tick, (uint32_t)now_us, latest.cx, have_obs && latest.valid,
                       (uint16_t)age_ms, e, theta_log, pan, I, mode_wire, flags);
        if (!link_send_sample(&f)) send_drops++;

        if (now_us - last_report_us >= REPORT_PERIOD_US) {
            link_send_textf("TIMING,%u,%.2f,%.2f,%d,%d", tick, sum_dt / (float)ticks_window * 1000.0f,
                            max_dt * 1000.0f, late, send_drops);
            // S0: fb_get_us - capture_us, per new frame. Between 0 and about one frame period (~135 ms).
            link_send_textf("FBWAIT,%d,%.1f,%.1f", fb_n, fb_n ? fb_sum_ms / (float)fb_n : 0.0f, fb_max_ms);
            sum_dt = 0; max_dt = 0; late = 0; send_drops = 0; ticks_window = 0;
            fb_sum_ms = 0; fb_max_ms = 0; fb_n = 0;
            last_report_us = now_us;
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
    if (esp_timer_create(&timer_args, &s_control_timer) != ESP_OK ||
        esp_timer_start_periodic(s_control_timer, CONTROL_RATE) != ESP_OK) {
        ESP_LOGE(TAG, "control timer failed");
    }
}
