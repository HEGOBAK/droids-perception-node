#pragma once
#include <stdbool.h>
#include "../m8/test_seq.h"

// M15: + LAT <0..300> ms of artificial extra delay on camera results (experiment; 0 = off, behaviour identical to M10). M10: + KP <1..60>, KI <10..200> (plain-PI gains, runtime) + DB <deg> (error deadband, 0..3, runtime). M9 = M8 commands + BORE <deg> (boresight, -5..5, runtime). M8 = M7 commands + TEST ... + PING n. PING never enters the queue (answered in the reader task).
typedef enum { CMD_MODE, CMD_ZERO, CMD_TRIM, CMD_TEST, CMD_TEST_OFF, CMD_BORE, CMD_DB, CMD_KP, CMD_KI, CMD_LAT, CMD_FILT } cmd_type_t;
typedef struct {
    cmd_type_t type;
    int value;              // MODE: 0 PID, 1 RL, 2 PRED. TRIM: microseconds. TEST: test_kind_t
    float arg;              // TEST HOLD: angle (deg), TEST STEP: amplitude (deg)
    int dwell_ms;           // TEST REV
    int cycles;             // TEST REV
} command_t;

#define CMD_LINE_MAX 32     // not LINE_MAX: that is a libc macro

// false = NAK. "PING n" is not a queued command: see commands_parse_ping().
bool commands_parse(const char *line, command_t *out);
bool commands_parse_ping(const char *line, long *n);     // "PING <0..999999>"
void commands_init(void);                                // starts the priority-2 reader task
bool commands_receive(command_t *out);                   // non-blocking; call at the start of each tick
