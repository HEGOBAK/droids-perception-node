#include "pipred.h"
#include <math.h>
#include <string.h>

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
