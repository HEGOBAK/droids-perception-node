#include "commands.h"

#include <stdlib.h>
#include <string.h>
#include "driver/uart.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "link.h"

static QueueHandle_t s_cmd_queue;

bool commands_parse(const char *line, command_t *out)
{
    if (strcmp(line, "MODE PID") == 0)  { out->type = CMD_MODE; out->value = 0; return true; }
    if (strcmp(line, "MODE RL") == 0)   { out->type = CMD_MODE; out->value = 1; return true; }
    if (strcmp(line, "MODE PRED") == 0) { out->type = CMD_MODE; out->value = 2; return true; }
    if (strcmp(line, "ZERO") == 0)      { out->type = CMD_ZERO; out->value = 0; return true; }
    if (strncmp(line, "TRIM ", 5) == 0) {
        char *end = NULL;
        long v = strtol(line + 5, &end, 10);
        if (end == line + 5 || *end != 0 || v < -100 || v > 100) return false;
        out->type = CMD_TRIM; out->value = (int)v;
        return true;
    }
    return false;
}

static void handle_line(const char *line)
{
    command_t cmd;
    if (commands_parse(line, &cmd) && xQueueSend(s_cmd_queue, &cmd, 0) == pdTRUE) {
        link_send_textf("ACK %s", line);
    } else {
        link_send_textf("NAK %s", line);
    }
}

static void commands_task(void *arg)     // priority 2
{
    uint8_t buf[32];
    char line[CMD_LINE_MAX + 1];
    size_t n = 0;
    bool overflow = false;
    while (1) {
        int got = uart_read_bytes(UART_NUM_0, buf, sizeof(buf), pdMS_TO_TICKS(100));
        for (int i = 0; i < got; i++) {
            char c = (char)buf[i];
            if (c == '\r') continue;
            if (c == '\n') {
                line[n] = 0;
                if (overflow) link_send_text("NAK LINE TOO LONG");
                else if (n > 0) handle_line(line);
                n = 0; overflow = false;
            } else if (n < CMD_LINE_MAX) {
                line[n++] = c;
            } else {
                overflow = true;
            }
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
