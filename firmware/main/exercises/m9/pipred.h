#pragma once
// M9 classical predictor. Pure C (no ESP-IDF): host/tests/test_m9.py compiles it with cc.
// Mirrors rl/baselines.py PIPred: pan history, alpha-beta-gamma filter on the world bearing w, prediction, RL features.
#include <stdbool.h>
#include <stdint.h>
#include "pipred_params.h"

#define PRED_HIST 64                 // one (t, pan) per 20 ms tick = 1.28 s

typedef struct {
    int64_t t[PRED_HIST];
    float pan[PRED_HIST];
    int first, count;                // ring buffer, oldest at `first`
    bool have;                       // an estimate exists
    float W, V, A;                   // bearing (deg), speed (deg/s), acceleration (deg/s^2) at tw_us
    int64_t tw_us;
} pipred_t;

void pipred_reset(pipred_t *p);                                  // start, ZERO, lost target: clears history and filter
void pipred_push_pan(pipred_t *p, int64_t t_us, float pan);      // once per control tick
float pipred_pan_at(const pipred_t *p, int64_t t_us);            // linear interpolation, clamps outside the buffer
// New valid frame: tc_us = capture_us - L0, e = (cx-79.5)/79.5, boresight_deg as in M8. Returns w (world bearing, deg).
float pipred_world_bearing(const pipred_t *p, int64_t tc_us, float e, float hfov_deg, float boresight_deg);
void pipred_update(pipred_t *p, const pipred_params_t *k, int64_t tc_us, float w);   // alpha-beta-gamma step
float pipred_predict(const pipred_t *p, int64_t now_us, float lead_s);               // w_pred
// The 3 extra RL inputs: [w_pred(now, no lead) - pan, v, min(now - tw, 0.5)]
void pipred_features(const pipred_t *p, int64_t now_us, float pan, float out[3]);
