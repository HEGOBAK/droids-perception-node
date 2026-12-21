#include "commands.h"

#include <stdlib.h>
#include <string.h>
#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "../m7/link.h"

static QueueHandle_t s_cmd_queue;

static bool parse_float(const char *s, float lo, float hi, float *out, char **end)
{
    *out = strtof(s, end);
    return *end != s && *out >= lo && *out <= hi;
}

bool commands_parse_ping(const char *line, long *n)
{
    if (strncmp(line, "PING ", 5) != 0) return false;
    char *end = NULL;
    long v = strtol(line + 5, &end, 10);
    if (end == line + 5 || *end != 0 || v < 0 || v > 999999) return false;
    *n = v;
    return true;
}

bool commands_parse(const char *line, command_t *out)
{
    memset(out, 0, sizeof(*out));
    if (strcmp(line, "MODE PID") == 0)  { out->type = CMD_MODE; out->value = 0; return true; }
    if (strcmp(line, "MODE RL") == 0)   { out->type = CMD_MODE; out->value = 1; return true; }
    if (strcmp(line, "MODE PRED") == 0) { out->type = CMD_MODE; out->value = 2; return true; }
    if (strcmp(line, "ZERO") == 0)      { out->type = CMD_ZERO; return true; }
    if (strncmp(line, "TRIM ", 5) == 0) {
        char *end = NULL;
        long v = strtol(line + 5, &end, 10);
        if (end == line + 5 || *end != 0 || v < -100 || v > 100) return false;
        out->type = CMD_TRIM; out->value = (int)v;
        return true;
    }
    if (strncmp(line, "BORE ", 5) == 0) {                            // BORE <deg>: camera boresight, deg (M8: -1.39)
        char *end = NULL;
        if (!parse_float(line + 5, -5.0f, 5.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_BORE;
        return true;
    }
    if (strncmp(line, "DB ", 3) == 0) {                              // DB <deg>: error deadband, deg; inside it the command is frozen (0 = off)
        char *end = NULL;
        if (!parse_float(line + 3, 0.0f, 3.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_DB;
        return true;
    }
    if (strncmp(line, "LAT ", 4) == 0) {                             // M15: LAT <0..300> ms extra camera-result delay (latency experiment)
        char *end = NULL;
        if (!parse_float(line + 4, 0.0f, 300.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_LAT;
        return true;
    }
    if (strncmp(line, "FILT ", 5) == 0) {                            // M15: FILT <0 shipped | 1 bank | 2 shipped with beta,gamma x0.5 | 3 S retuned classic | 4 L learned MLP>
        char *end = NULL;
        if (!parse_float(line + 5, 0.0f, 4.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_FILT;
        return true;
    }
    if (strncmp(line, "KP ", 3) == 0) {                              // KP <1..60>: plain-PI proportional gain
        char *end = NULL;
        if (!parse_float(line + 3, 1.0f, 60.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_KP;
        return true;
    }
    if (strncmp(line, "KI ", 3) == 0) {                              // KI <10..200>: plain-PI integral gain (>= 10: bumpless start divides by it)
        char *end = NULL;
        if (!parse_float(line + 3, 10.0f, 200.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_KI;
        return true;
    }
    if (strcmp(line, "TEST OFF") == 0)  { out->type = CMD_TEST_OFF; return true; }
    if (strncmp(line, "TEST HOLD ", 10) == 0) {                      // TEST HOLD <deg>, |deg| <= 40
        char *end = NULL;
        if (!parse_float(line + 10, -40.0f, 40.0f, &out->arg, &end) || *end != 0) return false;
        out->type = CMD_TEST; out->value = TEST_HOLD;
        return true;
    }
    if (strcmp(line, "TEST STEP") == 0 || strncmp(line, "TEST STEP ", 10) == 0) {   // TEST STEP [amp], default 30
        out->arg = 30.0f;
        if (line[9] == ' ') {
            char *end = NULL;
            if (!parse_float(line + 10, 1.0f, 40.0f, &out->arg, &end) || *end != 0) return false;
        }
        out->type = CMD_TEST; out->value = TEST_STEP;
        return true;
    }
    if (strcmp(line, "TEST REV") == 0 || strncmp(line, "TEST REV ", 9) == 0) {      // TEST REV [dwell_ms [cycles]]
        out->dwell_ms = REV_DEFAULT_DWELL_MS;
        out->cycles = REV_DEFAULT_CYCLES;
        if (line[8] == ' ') {
            char *end = NULL;
            long d = strtol(line + 9, &end, 10);
            if (end == line + 9 || d < 200 || d > 5000) return false;
            out->dwell_ms = (int)d;
            if (*end == ' ') {
                char *end2 = NULL;
                long c = strtol(end + 1, &end2, 10);
                if (end2 == end + 1 || *end2 != 0 || c < 1 || c > 20) return false;
                out->cycles = (int)c;
            } else if (*end != 0) {
                return false;
            }
        }
        out->type = CMD_TEST; out->value = TEST_REV;
        return true;
    }
    return false;
}

static void handle_line(const char *line)
{
    long n;
    if (commands_parse_ping(line, &n)) {            // answer at once, on this task: no 50/100 Hz loop jitter
        int64_t t = esp_timer_get_time();           // first thing after the line is complete
        link_send_textf("PONG %ld %lld", n, (long long)t);
        return;
    }
    command_t cmd;
    if (commands_parse(line, &cmd) && xQueueSend(s_cmd_queue, &cmd, 0) == pdTRUE) {
        link_send_textf("ACK %s", line);
    } else {
        link_send_textf("NAK %s", line);
    }
}

static void commands_task(void *arg)     // priority 2
{
    char line[CMD_LINE_MAX + 1];
    size_t n = 0;
    bool overflow = false;
    uint8_t c;
    while (1) {
        // One byte per call: uart_read_bytes(len > 1) waits the whole timeout for the rest, which would
        // delay a short line like "PING 7" by up to 100 ms and make the clock offset worthless.
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(100)) != 1) continue;
        if (c == '\r') continue;
        if (c == '\n') {
            line[n] = 0;
            if (overflow) link_send_text("NAK LINE TOO LONG");
            else if (n > 0) handle_line(line);
            n = 0; overflow = false;
        } else if (n < CMD_LINE_MAX) {
            line[n++] = (char)c;
        } else {
            overflow = true;
        }
    }
}

void commands_init(void)
{
    s_cmd_queue = xQueueCreate(8, sizeof(command_t));
    xTaskCreate(commands_task, "commands", 3072, NULL, 2, NULL);
}

bool commands_receive(command_t *out)
{
    return s_cmd_queue != NULL && xQueueReceive(s_cmd_queue, out, 0) == pdTRUE;
}
