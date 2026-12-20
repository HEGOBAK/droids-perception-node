#pragma once
// Copy of rl/pred_params.json ("pipred") + M8 numbers (rl/measured_m8.json). The json is the only source: edit it, then copy here.
typedef struct { float kp, ki, L0, alpha, beta, gamma, lead, ff, bl; } pipred_params_t;

static const pipred_params_t PRED_PARAMS = {   // M10 T5, rl/pred_params.json (L0 is vs the IMU time base: camera ~+5 ms - IMU delay ~15 ms; NOT the 65 ms of M8, that included ~60 ms screen latency)
    .kp = 3.5f, .ki = 10.0f, .L0 = 0.0f /* s */, .alpha = 0.7f, .beta = 0.7f, .gamma = 0.1f,
    .lead = 0.025f, .ff = 0.75f, .bl = 2.0f,
};

#define HFOV_DEG 22.28f       // M8 scale test (camera sweep 22.4)
