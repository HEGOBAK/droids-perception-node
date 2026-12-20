#include "test_seq.h"

#include <math.h>

void test_seq_start(test_seq_t *s, test_kind_t kind, float arg, int dwell_ms, int cycles)
{
    s->kind = kind;
    s->arg = arg;
    s->dwell_ms = dwell_ms > 0 ? dwell_ms : REV_DEFAULT_DWELL_MS;
    s->cycles = cycles > 0 ? cycles : REV_DEFAULT_CYCLES;
    s->phase = (kind == TEST_HOLD) ? 2 : 0;
    s->t_phase_us = 0;
    s->done_reported = false;
}

float test_rev_level(int stair)
{
    int j = stair % REV_STAIRS_PER_CYCLE;
    if (j < REV_STAIRS_PER_CYCLE / 2) return -REV_LIMIT_DEG + REV_STAIR_DEG * (float)(j + 1);
    return REV_LIMIT_DEG - REV_STAIR_DEG * (float)(j - REV_STAIRS_PER_CYCLE / 2 + 1);
}

bool test_seq_tick(test_seq_t *s, int64_t now_us, float theta_now, float *cmd_deg, bool *slew_limited)
{
    *slew_limited = true;
    if (s->kind == TEST_HOLD) { *cmd_deg = s->arg; return false; }

    float start = (s->kind == TEST_STEP) ? -s->arg : -REV_LIMIT_DEG;
    int settle_ms = (s->kind == TEST_STEP) ? STEP_SETTLE_MS : REV_SETTLE_MS;

    if (s->phase == 0) {                                    // walk to the start level with the normal slew limit
        *cmd_deg = start;
        if (fabsf(theta_now - start) < PREPOS_TOLERANCE_DEG) { s->phase = 1; s->t_phase_us = now_us; }
        return false;
    }
    if (s->phase == 1) {                                    // let it settle; the run clock starts at the end
        *cmd_deg = start;
        if (now_us - s->t_phase_us >= (int64_t)settle_ms * 1000) { s->phase = 2; s->t_phase_us = now_us; }
        return false;
    }
    if (s->phase == 2) {
        int64_t elapsed_ms = (now_us - s->t_phase_us) / 1000;
        if (s->kind == TEST_STEP) {
            int k = (int)(elapsed_ms / STEP_DWELL_MS);      // 0 = +amp, 1 = -amp, ...
            if (k < 2 * STEP_REPS) {
                *cmd_deg = (k % 2 == 0) ? s->arg : -s->arg;
                *slew_limited = false;
                return false;
            }
        } else {
            int k = (int)(elapsed_ms / s->dwell_ms);
            if (k < s->cycles * REV_STAIRS_PER_CYCLE) {
                *cmd_deg = test_rev_level(k);
                *slew_limited = false;
                return false;
            }
        }
        s->phase = 3;                                       // finished: back to 0 with the slew limit
    }
    *cmd_deg = 0.0f;
    if (!s->done_reported) { s->done_reported = true; return true; }
    return false;
}
