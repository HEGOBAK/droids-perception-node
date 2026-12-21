#pragma once
// Copy of rl/pred_params.json ("pipred") + M8 numbers (rl/measured_m8.json). The json is the only source: edit it, then copy here.
typedef struct { float kp, ki, L0, alpha, beta, gamma, lead, ff, bl; } pipred_params_t;

static const pipred_params_t PRED_PARAMS = {   // M10 T5, rl/pred_params.json (L0 is vs the IMU time base: camera ~+5 ms - IMU delay ~15 ms; NOT the 65 ms of M8, that included ~60 ms screen latency)
    .kp = 3.5f, .ki = 10.0f, .L0 = 0.0f /* s */, .alpha = 0.7f, .beta = 0.7f, .gamma = 0.1f,
    .lead = 0.025f, .ff = 0.75f, .bl = 2.0f,
};

#define HFOV_DEG 22.28f       // M8 scale test (camera sweep 22.4)

// AUDIT R6 / rig gate 9 (docs/AUDIT/R6_PREREG.md): per-FILT-mode parameters. 0 shipped, 1 bank (shipped params), 2 smoothed (shipped), 3 S = retuned pooled classic, 4 L = learned MLP predictor.
// Arms 3 and 4 come from results/AUDIT/r4/params.json (sim-tuned, never tuned on the rig). cal = the sim's servo gain assumption: the final command is divided by it (sim: rig.step(theta/cal)).
static const pipred_params_t ARM_PARAMS[5] = {
    { .kp = 3.5f, .ki = 10.0f, .L0 = 0.0f, .alpha = 0.7f, .beta = 0.7f, .gamma = 0.1f, .lead = 0.025f, .ff = 0.75f, .bl = 2.0f },
    { .kp = 3.5f, .ki = 10.0f, .L0 = 0.0f, .alpha = 0.7f, .beta = 0.7f, .gamma = 0.1f, .lead = 0.025f, .ff = 0.75f, .bl = 2.0f },
    { .kp = 3.5f, .ki = 10.0f, .L0 = 0.0f, .alpha = 0.7f, .beta = 0.7f, .gamma = 0.1f, .lead = 0.025f, .ff = 0.75f, .bl = 2.0f },
    { .kp = 5.0f, .ki = 40.0f, .L0 = -0.01f, .alpha = 0.5f, .beta = 0.7f, .gamma = 0.1f, .lead = 0.1f, .ff = 0.7f, .bl = 1.0f },
    { .kp = 2.0f, .ki = 80.0f, .L0 = -0.01f, .alpha = 0.7f, .beta = 0.5f, .gamma = 0.1f, .lead = 0.1f, .ff = 0.6f, .bl = 1.0f },
};
static const float ARM_CAL[5] = { 1.0f, 1.0f, 1.0f, 1.26f, 1.26f };
