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
    // M15 bank (FILT 1): 4 alpha-beta-gamma members mixed by softmax(-lam * EMA innovation^2); cleared by pipred_reset (memset)
    float bW[4], bV[4], bA[4], bEma[4];
    int bN;
    // AUDIT R6 learned predictor (FILT 4): last 8 frame samples (tc_us, w), oldest first
    int64_t sT[8]; float sW[8]; int sN;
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

// M15: filter bank (rl/m15_pred.py Bank, lam 4, r 0.1). Call pipred_bank_update at every new valid frame (tc_us, w) and pipred_bank_predict instead of pipred_predict.
void pipred_bank_update(pipred_t *p, int64_t tc_us, float w);
float pipred_bank_predict(const pipred_t *p, int64_t now_us, float lead_s);

// AUDIT R6: learned predictor (rl/m15_pred.Learned, weights in mlp_weights.h). Update at every new valid frame, predict instead of pipred_predict.
void pipred_mlp_update(pipred_t *p, int64_t tc_us, float w);
float pipred_mlp_predict(const pipred_t *p, int64_t now_us, float lead_s);
