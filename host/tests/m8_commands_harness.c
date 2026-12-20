// Host harness for firmware/main/exercises/m8/commands.c: parse the lines given as arguments, print the result.
#include <stdio.h>
#include "commands.h"
#include "freertos/queue.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "link.h"
unsigned char g_q[64]; int g_q_len;
QueueHandle_t xQueueCreate(int n, int size) { (void)n; (void)size; return (QueueHandle_t)1; }
int xQueueSend(QueueHandle_t q, const void *i, int t) { (void)q; (void)i; (void)t; return 1; }
int xQueueReceive(QueueHandle_t q, void *i, int t) { (void)q; (void)i; (void)t; return 0; }
int uart_read_bytes(int n, void *b, uint32_t l, int t) { (void)n; (void)b; (void)l; (void)t; return 0; }
int64_t esp_timer_get_time(void) { return 0; }
bool link_send_text(const char *t) { (void)t; return true; }
bool link_send_textf(const char *f, ...) { (void)f; return true; }
int main(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        command_t c; long n = -1;
        if (commands_parse_ping(argv[i], &n)) { printf("PING %ld\n", n); continue; }
        if (!commands_parse(argv[i], &c)) { printf("NAK\n"); continue; }
        printf("OK type=%d value=%d arg=%.3f dwell=%d cycles=%d\n", c.type, c.value, c.arg, c.dwell_ms, c.cycles);
    }
    return 0;
}
