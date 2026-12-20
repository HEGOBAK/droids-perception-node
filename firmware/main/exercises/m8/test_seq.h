#pragma once
// M8 open-loop test sequences. Pure C (no ESP-IDF): host/tests/test_m8_seq.py compiles it with cc.
// The control task calls test_seq_tick() once per tick while a TEST runs; the PI tracker is off.
#include <stdbool.h>
#include <stdint.h>

typedef enum { TEST_NONE = 0, TEST_HOLD, TEST_STEP, TEST_REV } test_kind_t;

#define STEP_DWELL_MS 1000
#define STEP_REPS 10                 // one rep = +amp then -amp
#define STEP_SETTLE_MS 1000          // at -amp before the clock starts
#define REV_LIMIT_DEG 4.0f
#define REV_STAIR_DEG 0.25f
#define REV_STAIRS_PER_CYCLE 64      // 32 up (-3.75 .. +4) then 32 down (+3.75 .. -4)
#define REV_DEFAULT_DWELL_MS 800
#define REV_DEFAULT_CYCLES 5
#define REV_SETTLE_MS 2000           // at -4 before the clock starts
#define PREPOS_TOLERANCE_DEG 0.3f

typedef struct {
    test_kind_t kind;
    float arg;                       // HOLD: angle, STEP: amplitude
    int dwell_ms;                    // REV
    int cycles;                      // REV
    int phase;                       // 0 move to start (slew limited), 1 settle, 2 run, 3 finished
    int64_t t_phase_us;
    bool done_reported;
} test_seq_t;

void test_seq_start(test_seq_t *s, test_kind_t kind, float arg, int dwell_ms, int cycles);

// One tick. Sets the commanded angle and whether the normal slew limit applies.
// Returns true exactly once, on the first tick after the sequence ended (send "TEST x DONE").
bool test_seq_tick(test_seq_t *s, int64_t now_us, float theta_now, float *cmd_deg, bool *slew_limited);

// Level at stair index (0-based, counted from the start of the run) for TEST REV.
float test_rev_level(int stair);
