#pragma once
// M11 policy: 11 inputs -> 32 tanh -> 32 tanh -> 1 linear, residual in degrees. Pure C (no ESP-IDF):
// host/tests/test_m11.py compiles policy.c with cc and compares it with numpy.
#include <stdbool.h>
#include "policy_weights.h"      // defines only (the arrays are compiled into policy.c)

// obs[POLICY_N_OBS] in the order of rl/sim.py ResidualEnv.observe. Returns false (and *residual_deg = 0)
// if an input or the output is not finite. Otherwise *residual_deg = clip(out, -1, 1) * POLICY_RES_MAX_DEG.
bool policy_forward(const float *obs, float *residual_deg);

// Runs the POLICY_TEST_IN vectors; returns max |C - numpy| in deg (>= 0), or -1 if POLICY_PRED_PARAMS differs from PRED_PARAMS.
float policy_self_test(void);
