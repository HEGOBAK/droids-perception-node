#pragma once
// Copy of rl/pred_params.json ("pipred") + M8 numbers (rl/measured_m8.json). The json is the only source: edit it, then copy here.
typedef struct { float kp, ki, L0, alpha, beta, gamma, lead, ff, bl; } pipred_params_t;

static const pipred_params_t PRED_PARAMS = {
    .kp = 40.0f, .ki = 20.0f, .L0 = 0.065f /* s, M8: 64.7 ms */, .alpha = 0.5f, .beta = 0.9f, .gamma = 0.02f,
    .lead = 0.025f, .ff = 0.5f, .bl = 2.0f,
};

#define HFOV_DEG 22.28f       // M8 scale test (camera sweep 22.4)
