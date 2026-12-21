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
#include "../m8/vision.h"
#include "commands.h"
#include "../m8/test_seq.h"
#include "pipred.h"
#include "../m7/link.h"
#include "../m7/pan_imu.h"
#include "../m7/telemetry.h"

// M9 = M8 control (TEST mode, camera stamps) + the M7 re-tune (PAN_SIGN -1, zero after centring, STABILIZE off, PI 15/120)
//      + boresight correction (BORE) + MODE PRED (pipred.c: predicted error into its own PI).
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
static const float KP_DEFAULT = 8;       // M10: 8 (was 15): 15/120 limit-cycled to 22 deg on a still dot
static const float KI_DEFAULT = 120;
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
static const float LIMP_PAN_DEG = 22.0f;            // hard cutoff: |pan| beyond this (or a latched stall) -> servo off until reboot
static const float PRED_DT = 0.02f;                  // fixed PI step in PRED, like rl/baselines.py DT
static const bool STABILIZE = false;     // see exercises/m7/control.c: the IMU rides on the turntable the servo drives
static const int CENTRE_HOLD_TICKS = 75;   // 1.5 s at the centre pulse before pan is zeroed and tracking starts
static const float DB_DEFAULT_DEG = 0.5f;               // M10: DB <deg> at run time; 0 = off (M9 behaviour). 0.5: still +10 pulse updates 30/s -> 0, error 1.0 -> 0.23 deg (PI)
static const float BORESIGHT_DEFAULT_DEG = -1.39f;   // M8; re-measured at M9 start, BORE <deg> overrides at run time
static const int64_t PRED_LOST_US = 500000;          // no valid frame for this long: estimate dropped, plain PI
static const int PRED_DEBUG_EVERY = 10;              // PRED text frame every 10 ticks
static const int MIN_PULSE_US = 1050;
static const int MAX_PULSE_US = 1950;
static const float SLEW_DEG_PER_S = 150.0f;   // = MAX_STEP_DEG per 20 ms tick
static const int64_t REPORT_PERIOD_US = 5000000;
#define DEG2RAD_F 0.017453292519943295f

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
    bool limp = false;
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
    int centre_ticks = 0;
    // M9 state
    pipred_t pp;
    pipred_reset(&pp);
    float boresight = BORESIGHT_DEFAULT_DEG;
    float e_ref = tanf(boresight * DEG2RAD_F) / tanf(HFOV_DEG * DEG2RAD_F);   // e where the dot is at bearing = pan
    float Ip = 0, prev_cmd = 0, dir = 0;
    float KP = KP_DEFAULT, KI = KI_DEFAULT;   // M10: plain-PI gains, KP <v> / KI <v> at run time
    int filt_mode = 0;                     // M15: FILT command: 0 shipped, 1 bank, 2 smoothed
    int64_t lat_us = 0;                    // M15: artificial extra delay of camera results (LAT command), 0 = off
    vision_result_t dl_buf[16]; int64_t dl_seen[16]; int dl_n = 0; int64_t dl_last_frame = -1; vision_result_t dl_eff = {0}; bool dl_have = false;
    float db_deg = DB_DEFAULT_DEG;         // M10: error deadband with hysteresis (resume at 1.5x); command + integrator frozen inside
    bool db_hold = false, db_hold_p = false;
    bool pred_was_active = false;
    int64_t last_pan_t = 0, last_valid_us = 0;
    float dbg_w = 0;
    int dbg_tick = 0;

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
            else if (cmd.type == CMD_KP) { KP = cmd.arg; }
            else if (cmd.type == CMD_KI) { KI = cmd.arg; I = 0; }
            else if (cmd.type == CMD_FILT) { filt_mode = (int)lroundf(cmd.arg); pipred_reset(&pp); }
            else if (cmd.type == CMD_LAT) { lat_us = (int64_t)lroundf(cmd.arg * 1000.0f); dl_n = 0; dl_have = false; }
            else if (cmd.type == CMD_DB) { db_deg = cmd.arg; db_hold = db_hold_p = false; }
            else if (cmd.type == CMD_BORE) { boresight = cmd.arg; e_ref = tanf(boresight * DEG2RAD_F) / tanf(HFOV_DEG * DEG2RAD_F); }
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

        // ZERO after the servo has centred: hold the centre pulse first, then take pan_ref.
        if (centre_ticks < CENTRE_HOLD_TICKS && ++centre_ticks == CENTRE_HOLD_TICKS) zero_requested = true;
        bool centring = centre_ticks < CENTRE_HOLD_TICKS;

        base_est = 0;
        float theta = 0, e = 0;
        bool clamped = false;

        sensor_packet_t imu_packet = {0};
        bool pan_fresh = false;
        if (get_sensor_packet(&imu_packet) == pdTRUE) {
            pan_fresh = imu_packet.valid && (now_us - imu_packet.time_us) < SENSOR_STALE_LIMIT_US;
            if (pan_fresh && zero_requested && !centring) {
                pan_ref = imu_packet.pan_deg;           // ZERO: pan = 0 now; old pans are in the old zero
                zero_requested = false;
                pipred_reset(&pp); Ip = 0; prev_cmd = 0; dir = 0; pred_was_active = false;
            }
            if (pan_fresh && pan_ref != -100000000) {
                pan = imu_packet.pan_deg - pan_ref;
                if (imu_packet.time_us > last_pan_t) { pipred_push_pan(&pp, imu_packet.time_us, pan); last_pan_t = imu_packet.time_us; }
            }
            if (STABILIZE && pan_fresh && !test_active && (now_us - last_target_us) < LOST_TARGET_LIMIT_US) {
                float be = pan - last_theta;
                base_est = be < -BASE_EST_MAX_DEG ? -BASE_EST_MAX_DEG : (be > BASE_EST_MAX_DEG ? BASE_EST_MAX_DEG : be);
            } else if (!test_active) {
                base_est *= BASE_EST_DECAY;
            }
            pan_rate = imu_packet.rate_dps;
        }

        const pipred_params_t *ap = &ARM_PARAMS[filt_mode];   // AUDIT R6: per-arm PRED parameters (modes 0-2 = PRED_PARAMS)
        const float cal = ARM_CAL[filt_mode];
        vision_result_t latest = {0};
        bool have_obs = false, observation_fresh = false;
        bool pan_ok = pan_ref != -100000000;
        vision_result_t raw = {0};
        bool raw_ok = observation_queue && xQueuePeek(observation_queue, &raw, 0) == pdTRUE;
        if (raw_ok && lat_us > 0) {                              // M15: delay line. Frames become visible lat_us after they were first seen; capture_us is untouched
            if ((int64_t)raw.frame != dl_last_frame) {
                dl_last_frame = (int64_t)raw.frame;
                if (dl_n == 16) { for (int i = 1; i < 16; i++) { dl_buf[i-1] = dl_buf[i]; dl_seen[i-1] = dl_seen[i]; } dl_n--; }
                dl_buf[dl_n] = raw; dl_seen[dl_n] = now_us; dl_n++;
            }
            int pick = -1;
            for (int i = 0; i < dl_n; i++) if (now_us - dl_seen[i] >= lat_us) pick = i;
            if (pick >= 0) { dl_eff = dl_buf[pick]; dl_have = true; for (int i = pick + 1; i < dl_n; i++) { dl_buf[i-pick-1] = dl_buf[i]; dl_seen[i-pick-1] = dl_seen[i]; } dl_n -= pick + 1; }
            raw_ok = dl_have; if (dl_have) raw = dl_eff;
        }
        if (raw_ok) { latest = raw; }
        if (raw_ok) {
            have_obs = true;
            observation_fresh = latest.valid && (now_us - latest.capture_us) < OBSERVATION_STALE_LIMIT_US;
            if (latest.frame != last_frame) {                    // a new frame
                last_frame = latest.frame;
                float w = (latest.fb_get_us - latest.capture_us) / 1000.0f;   // S0: how long it waited for fb_get
                fb_sum_ms += w; fb_n++;
                if (w > fb_max_ms) fb_max_ms = w;
                if (latest.valid && pan_ok && pan_fresh) {       // P2/P3: world bearing at capture - L0, then the filter
                    int64_t tc_us = latest.capture_us - (int64_t)lroundf(ap->L0 * 1e6f);
                    float e_raw = (latest.cx - 79.5f) / 79.5f;
                    dbg_w = pipred_world_bearing(&pp, tc_us, e_raw, HFOV_DEG, boresight);
                    if (filt_mode == 1) pipred_bank_update(&pp, tc_us, dbg_w);       // bank first: needs the previous tw_us
                    if (filt_mode == 4) pipred_mlp_update(&pp, tc_us, dbg_w);
                    if (filt_mode == 2) { pipred_params_t sm = PRED_PARAMS; sm.beta *= 0.5f; sm.gamma *= 0.5f; pipred_update(&pp, &sm, tc_us, dbg_w); }
                    else pipred_update(&pp, ap, tc_us, dbg_w);
                    last_valid_us = now_us;
                }
            }
            if (observation_fresh) e = (latest.cx - 79.5f) / 79.5f - e_ref;     // boresight-corrected
        }
        if (pp.have && now_us - last_valid_us > PRED_LOST_US) { pp.have = false; }   // keeps the history, drops the estimate

        bool pred_active = !test_active && !centring && mode == 2 && pp.have && pan_ok && pan_fresh;
        float w_pred = pp.have ? (filt_mode == 1 ? pipred_bank_predict(&pp, now_us, ap->lead) : filt_mode == 4 ? pipred_mlp_predict(&pp, now_us, ap->lead) : pipred_predict(&pp, now_us, ap->lead)) : 0.0f;
        float dbg_e_p = 0;
        if (test_active) {
            // tracker off: e is only logged
        } else if (pred_active) {
            // P4: PI on the predicted error (its own gains) + feed-forward + backlash inverse
            float e_p = -(w_pred - pan) / HFOV_DEG;
            dbg_e_p = e_p;
            if (!pred_was_active) { Ip = (-(theta_track - ap->ff * w_pred) - ap->kp * e_p) / ap->ki; db_hold_p = false; }   // bumpless
            float e_p_deg = fabsf(w_pred - pan);
            if (db_deg > 0.0f) { if (!db_hold_p && e_p_deg < db_deg) db_hold_p = true; else if (db_hold_p && e_p_deg > 1.5f * db_deg) db_hold_p = false; }
            else db_hold_p = false;
            if (!db_hold_p) {                                                    // inside the deadband: command and integrator stay as they are
                float I_try = Ip + e_p * PRED_DT;
                if (fabsf(ap->kp * e_p + ap->ki * I_try) < LIMIT_DEG) Ip = I_try;
                float cmd = ap->ff * w_pred + SIGN * (ap->kp * e_p + ap->ki * Ip);
                if (fabsf(cmd - prev_cmd) > 0.05f) dir = cmd > prev_cmd ? 1.0f : -1.0f;
                prev_cmd = cmd;
                theta_track = cmd + dir * ap->bl / 2.0f;
            }
            last_target_us = now_us;
        } else if (observation_fresh) {
            if (pred_was_active) { I = (-theta_track - KP * e) / KI; db_hold = false; }   // bumpless back to the plain PI
            last_target_us = now_us;
            float e_deg = fabsf(e) * HFOV_DEG;                                    // M10 deadband: freeze command + integrator inside it
            if (db_deg > 0.0f) { if (!db_hold && e_deg < db_deg) db_hold = true; else if (db_hold && e_deg > 1.5f * db_deg) db_hold = false; }
            else db_hold = false;
            if (!db_hold) {
                float I_try = I + e * dt;
                float u = KP * e + KI * I_try;
                if (fabsf(u) < LIMIT_DEG) I = I_try;
                theta_track = SIGN * (KP * e + KI * I);
            }
        } else if (have_obs && now_us - last_target_us > LOST_TARGET_LIMIT_US) {
            I = 0;
        }
        pred_was_active = pred_active;
        if (centring) { theta_track = 0; I = 0; Ip = 0; base_est = 0; pred_was_active = false; }

        if (!test_active && ++dbg_tick >= PRED_DEBUG_EVERY) {
            dbg_tick = 0;
            // PRED,t_s,pan,pan_at(now-200ms),w,v,w_pred,e_p  (P1-P4 checks; silence before M11)
            link_send_textf("PRED,%.3f,%.2f,%.2f,%.2f,%.2f,%.2f,%.3f,%s,%u,%d", (double)now_us * 1e-6, (double)pan,
                            (double)pipred_pan_at(&pp, now_us - 200000), (double)(pp.have ? pp.W : 0.0f),
                            (double)(pp.have ? pp.V : 0.0f), (double)w_pred, (double)dbg_e_p,
                            have_obs && latest.reason ? latest.reason : "-", (unsigned)latest.red_pixels, latest.blobs);
        }
        (void)dbg_w;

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
            if (stalled) { theta = 0; theta_track = 0; I = 0; Ip = 0; base_est = 0; }
            theta = clamp(theta, last_theta - MAX_STEP_DEG, last_theta + MAX_STEP_DEG, &clamped);
        }
        // 0.5 us servo resolution: a 0.25 deg stair is 3.125 us = 6 or 7 ticks. us/deg is read back from servo.c.
        const float us_per_deg = ((float)servo_angle_to_us(10.0f) - (float)servo_angle_to_us(-10.0f)) / 20.0f;
        const float neutral_us = (float)servo_angle_to_us(0.0f);
        float pulse_f = neutral_us + (theta / cal) * us_per_deg + (float)(HORN_OFFSET_US + trim_us);
        pulse_f = clamp(pulse_f, (float)MIN_PULSE_US, (float)MAX_PULSE_US, &clamped);
        if (!limp && ((pan_ok && pan_fresh && fabsf(pan) > LIMP_PAN_DEG) || stalled)) {
            limp = true;
            link_send_textf("LIMP pan=%.1f stalled=%d: servo off until reboot", (double)pan, (int)stalled);
        }
        if (limp) { if (s_with_servo) servo_release(); pulse_f = 0; theta = 0; }
        else if (s_with_servo) { float got = servo_set_pulse_us_f(pulse_f); if (got > 0) pulse_f = got; }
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
