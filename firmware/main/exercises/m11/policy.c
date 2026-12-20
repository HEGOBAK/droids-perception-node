#define POLICY_WEIGHTS_DEFINE_ARRAYS
#include "policy.h"
#include <math.h>
#include "../m9/pipred_params.h"

static void dense(const float *W, const float *b, const float *in, int n_in, float *out, int n_out, bool act)
{
    for (int j = 0; j < n_out; j++) {
        float sum = b[j];
        for (int i = 0; i < n_in; i++) sum += W[j * n_in + i] * in[i];
        out[j] = act ? tanhf(sum) : sum;
    }
}

bool policy_forward(const float *obs, float *residual_deg)
{
    float x[POLICY_N_OBS], h1[POLICY_N_H1], h2[POLICY_N_H2], o[1];
    *residual_deg = 0.0f;
    for (int i = 0; i < POLICY_N_OBS; i++) {
        float v = (obs[i] - POLICY_OBS_MEAN[i]) * POLICY_OBS_INV_STD[i];
        if (!isfinite(v)) return false;
        x[i] = v > POLICY_OBS_CLIP ? POLICY_OBS_CLIP : (v < -POLICY_OBS_CLIP ? -POLICY_OBS_CLIP : v);
    }
    dense(&POLICY_W1[0][0], POLICY_B1, x, POLICY_N_OBS, h1, POLICY_N_H1, true);
    dense(&POLICY_W2[0][0], POLICY_B2, h1, POLICY_N_H1, h2, POLICY_N_H2, true);
    dense(&POLICY_W3[0][0], POLICY_B3, h2, POLICY_N_H2, o, 1, false);
    if (!isfinite(o[0])) return false;
    float a = o[0] > 1.0f ? 1.0f : (o[0] < -1.0f ? -1.0f : o[0]);
    *residual_deg = a * POLICY_RES_MAX_DEG;
    return true;
}

float policy_self_test(void)
{
    static const pipred_params_t trained = POLICY_PRED_PARAMS;
    if (trained.kp != PRED_PARAMS.kp || trained.ki != PRED_PARAMS.ki || trained.L0 != PRED_PARAMS.L0 ||
        trained.alpha != PRED_PARAMS.alpha || trained.beta != PRED_PARAMS.beta || trained.gamma != PRED_PARAMS.gamma ||
        trained.lead != PRED_PARAMS.lead || trained.ff != PRED_PARAMS.ff || trained.bl != PRED_PARAMS.bl)
        return -1.0f;
    float worst = 0.0f;
    for (int k = 0; k < POLICY_N_TESTS; k++) {
        float r;
        if (!policy_forward(POLICY_TEST_IN[k], &r)) return 1e9f;
        float d = fabsf(r - POLICY_TEST_OUT[k]);
        if (d > worst) worst = d;
    }
    return worst;
}
