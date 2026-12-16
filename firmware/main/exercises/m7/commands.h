#pragma once
#include <stdbool.h>

typedef enum { CMD_MODE, CMD_ZERO, CMD_TRIM } cmd_type_t;
typedef struct {
    cmd_type_t type;
    int value;              // MODE: 0 PID, 1 RL, 2 PRED. TRIM: microseconds.
} command_t;

#define CMD_LINE_MAX 32     // not LINE_MAX: that is a libc macro

bool commands_parse(const char *line, command_t *out);   // false = NAK
void commands_init(void);                                // starts the priority-2 reader task
bool commands_receive(command_t *out);                   // non-blocking; call at the start of each tick
