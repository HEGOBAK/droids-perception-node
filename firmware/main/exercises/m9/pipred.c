#include "pipred.h"
#include <math.h>
#include <string.h>
#include "mlp_weights.h"

#define DEG2RAD 0.017453292519943295f
#define RAD2DEG 57.29577951308232f

void pipred_reset(pipred_t *p) { memset(p, 0, sizeof(*p)); }

void pipred_push_pan(pipred_t *p, int64_t t_us, float pan)
{
    int idx;
    if (p->count < PRED_HIST) { idx = (p->first + p->count) % PRED_HIST; p->count++; }
    else { idx = p->first; p->first = (p->first + 1) % PRED_HIST; }
    p->t[idx] = t_us; p->pan[idx] = pan;
}

float pipred_pan_at(const pipred_t *p, int64_t t_us)
{
    if (p->count == 0) return 0.0f;
    int a0 = p->first, an = (p->first + p->count - 1) % PRED_HIST;
    if (t_us <= p->t[a0]) return p->pan[a0];
    if (t_us >= p->t[an]) return p->pan[an];
    for (int k = 0; k + 1 < p->count; k++) {
        int a = (p->first + k) % PRED_HIST, b = (p->first + k + 1) % PRED_HIST;
        if (p->t[a] <= t_us && t_us <= p->t[b]) {
            if (p->t[b] == p->t[a]) return p->pan[b];
            float f = (float)(t_us - p->t[a]) / (float)(p->t[b] - p->t[a]);
            return p->pan[a] + (p->pan[b] - p->pan[a]) * f;
        }
    }
    return p->pan[an];
}

// bearing - pan = boresight - alpha, alpha = atan(e tan(hfov))  (host/analyze_m8.py: e = -tan(bearing - pan - boresight)/tan(hfov))
float pipred_world_bearing(const pipred_t *p, int64_t tc_us, float e, float hfov_deg, float boresight_deg)
{
    return pipred_pan_at(p, tc_us) - atanf(e * tanf(hfov_deg * DEG2RAD)) * RAD2DEG + boresight_deg;
}

void pipred_update(pipred_t *p, const pipred_params_t *k, int64_t tc_us, float w)
{
    float dt = (float)(tc_us - p->tw_us) * 1e-6f;
    if (!p->have || dt <= 0.0f || dt > 0.5f) {                   // first frame or a gap: restart
        p->W = w; p->V = 0.0f; p->A = 0.0f; p->have = true;
    } else {
        float pred = p->W + p->V * dt + 0.5f * p->A * dt * dt;
        float r = w - pred;
        p->W = pred + k->alpha * r;
        p->V += p->A * dt + k->beta * r / dt;
        p->A += 2.0f * k->gamma * r / (dt * dt);
    }
    p->tw_us = tc_us;
}

float pipred_predict(const pipred_t *p, int64_t now_us, float lead_s)
{
    float tau = (float)(now_us - p->tw_us) * 1e-6f + lead_s;
    return p->W + p->V * tau + 0.5f * p->A * tau * tau;
}

void pipred_features(const pipred_t *p, int64_t now_us, float pan, float out[3])
{
    float since = (float)(now_us - p->tw_us) * 1e-6f;
    out[0] = p->W + p->V * since - pan;       // rl/baselines.py features(): no acceleration term, no lead
    out[1] = p->V;
    out[2] = since < 0.5f ? since : 0.5f;
}

// ---- M15 filter bank. tw_us is shared with the shipped filter (set by pipred_update, which must run on the same frame AFTER this call).
static const float BANK_M[4][3] = {{0.7f, 0.3f, 0.0f}, {0.7f, 0.5f, 0.1f}, {0.8f, 0.8f, 0.3f}, {0.9f, 1.2f, 0.6f}};   // alpha, beta, gamma
#define BANK_LAM 4.0f
#define BANK_R 0.1f

void pipred_bank_update(pipred_t *p, int64_t tc_us, float w)
{
    float dt = (float)(tc_us - p->tw_us) * 1e-6f;                // tw_us still holds the PREVIOUS frame time here
    if (p->bN == 0 || !p->have || dt <= 0.0f || dt > 0.5f) {
        for (int k = 0; k < 4; k++) { p->bW[k] = w; p->bV[k] = 0.0f; p->bA[k] = 0.0f; }
        p->bN = p->bN + 1;
        return;
    }
    for (int k = 0; k < 4; k++) {
        float pred = p->bW[k] + p->bV[k] * dt + 0.5f * p->bA[k] * dt * dt;
        float r = w - pred;
        p->bEma[k] = (p->bN > 1) ? (1.0f - BANK_R) * p->bEma[k] + BANK_R * r * r : r * r;
        p->bW[k] = pred + BANK_M[k][0] * r;
        p->bV[k] += p->bA[k] * dt + BANK_M[k][1] * r / dt;
        p->bA[k] += 2.0f * BANK_M[k][2] * r / (dt * dt);
    }
    p->bN++;
}

float pipred_bank_predict(const pipred_t *p, int64_t now_us, float lead_s)
{
    float tau = (float)(now_us - p->tw_us) * 1e-6f + lead_s;
    float z[4], zmax = -1e30f, sum = 0.0f, out = 0.0f;
    for (int k = 0; k < 4; k++) { z[k] = -BANK_LAM * p->bEma[k]; if (z[k] > zmax) zmax = z[k]; }
    for (int k = 0; k < 4; k++) { z[k] = expf(z[k] - zmax); sum += z[k]; }
    for (int k = 0; k < 4; k++) out += z[k] / sum * (p->bW[k] + p->bV[k] * tau + 0.5f * p->bA[k] * tau * tau);
    return out;
}

// ---- AUDIT R6 learned predictor. Mirrors rl/m15_pred.py: samples reset after a >0.5 s gap, feats(): last K=8 (w_i - w_last, t_i - t_last) newest-first, then now + lead - t_last.
void pipred_mlp_update(pipred_t *p, int64_t tc_us, float w)
{
    if (p->sN > 0 && (float)(tc_us - p->sT[p->sN - 1]) * 1e-6f > 0.5f) p->sN = 0;
    if (p->sN == 8) { for (int i = 1; i < 8; i++) { p->sT[i - 1] = p->sT[i]; p->sW[i - 1] = p->sW[i]; } p->sN = 7; }
    p->sT[p->sN] = tc_us; p->sW[p->sN] = w; p->sN++;
}

float pipred_mlp_predict(const pipred_t *p, int64_t now_us, float lead_s)
{
    if (p->sN == 0) return 0.0f;
    float x[MLP_IN] = {0}, a[MLP_H], b[MLP_H];
    int n = p->sN; float wl = p->sW[n - 1]; int64_t tl = p->sT[n - 1];
    for (int i = 0; i < n - 1; i++) { int j = n - 2 - i; x[2 * i] = p->sW[j] - wl; x[2 * i + 1] = (float)(p->sT[j] - tl) * 1e-6f; }
    x[MLP_IN - 1] = (float)(now_us - tl) * 1e-6f + lead_s;
    for (int i = 0; i < MLP_IN; i++) x[i] = (x[i] - MLP_MU[i]) / MLP_SD[i];
    for (int j = 0; j < MLP_H; j++) { float s = MLP_B0[j]; for (int i = 0; i < MLP_IN; i++) s += x[i] * MLP_W0[i][j]; a[j] = s > 0.0f ? s : 0.0f; }
    for (int j = 0; j < MLP_H; j++) { float s = MLP_B1[j]; for (int i = 0; i < MLP_H; i++) s += a[i] * MLP_W1[i][j]; b[j] = s > 0.0f ? s : 0.0f; }
    float o = MLP_B2[0]; for (int i = 0; i < MLP_H; i++) o += b[i] * MLP_W2[i][0];
    return wl + o * MLP_YSD;
}
