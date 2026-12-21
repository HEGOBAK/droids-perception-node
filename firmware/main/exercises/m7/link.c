#include "link.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "driver/uart.h"
#include "driver/uart_vfs.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#if LINK_PORT != LINK_UART0
#error "only LINK_UART0 is implemented (U0 says CH343)"
#endif

#define LINK_UART UART_NUM_0
#define TEXT_MAX 64
#define MSG_MAX 130                     // M11b: the OBS frame with 27 inputs is 17 + 4n = 125 bytes (TEXT frames: 4 + 64 + 2)
#define QUEUE_SLOTS 32

typedef struct {
    uint8_t len;
    uint8_t data[MSG_MAX];
} link_msg_t;

static QueueHandle_t s_queue;
static volatile bool s_drop_pending;
static volatile unsigned s_drop_total;

static bool enqueue(const uint8_t *bytes, size_t len)
{
    if (s_queue == NULL) return false;
    link_msg_t m = { .len = (uint8_t)len };
    memcpy(m.data, bytes, len);
    if (xQueueSend(s_queue, &m, 0) != pdTRUE) {      // timeout 0: never wait
        s_drop_pending = true;
        s_drop_total++;
        return false;
    }
    return true;
}

bool link_send_sample(const telemetry_frame_t *f)
{
    return enqueue((const uint8_t *)f, sizeof(*f));
}

bool link_send_text(const char *text)
{
    uint8_t frame[4 + TEXT_MAX + 2];
    size_t n = strlen(text);
    if (n > TEXT_MAX) n = TEXT_MAX;
    frame[0] = 0xA5; frame[1] = 0x5A; frame[2] = 0x12; frame[3] = (uint8_t)n;
    memcpy(&frame[4], text, n);
    uint16_t crc = crc16_ccitt_false(&frame[2], 2 + n);
    frame[4 + n] = crc & 0xFF;
    frame[5 + n] = crc >> 8;
    return enqueue(frame, 6 + n);
}

bool link_send_obs(uint16_t seq, uint32_t t_us, const float *obs, int n, float residual, uint8_t flags)
{
    uint8_t frame[MSG_MAX];
    if (n < 1 || 17 + 4 * n > (int)sizeof(frame)) return false;
    size_t o = 0;
    frame[o++] = 0xA5; frame[o++] = 0x5A; frame[o++] = 0x13;
    memcpy(&frame[o], &seq, 2); o += 2;
    memcpy(&frame[o], &t_us, 4); o += 4;
    frame[o++] = (uint8_t)n;
    memcpy(&frame[o], obs, 4 * (size_t)n); o += 4 * (size_t)n;
    memcpy(&frame[o], &residual, 4); o += 4;
    frame[o++] = flags;
    uint16_t crc = crc16_ccitt_false(&frame[2], o - 2);
    frame[o++] = crc & 0xFF;
    frame[o++] = crc >> 8;
    return enqueue(frame, o);
}

bool link_send_textf(const char *fmt, ...)
{
    char buf[TEXT_MAX + 1];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    return link_send_text(buf);
}

bool link_take_drop_flag(void)
{
    bool d = s_drop_pending;
    s_drop_pending = false;
    return d;
}

unsigned link_drop_total(void) { return s_drop_total; }

// ESP_LOG -> TEXT frames (strips colour codes, trailing newline)
static int log_to_text(const char *fmt, va_list args)
{
    char raw[128], out[TEXT_MAX + 1];
    int n = vsnprintf(raw, sizeof(raw), fmt, args);
    size_t o = 0;
    for (size_t i = 0; raw[i] && o < TEXT_MAX; i++) {
        if (raw[i] == 0x1B) {                        // skip ESC [ ... m
            while (raw[i] && raw[i] != 'm') i++;
            if (!raw[i]) break;
            continue;
        }
        if ((unsigned char)raw[i] < 32) continue;
        out[o++] = raw[i];
    }
    out[o] = 0;
    if (o > 0) link_send_text(out);
    return n;
}

static void writer_task(void *arg)    // priority 1
{
    link_msg_t m;
    while (1) {
        if (xQueueReceive(s_queue, &m, portMAX_DELAY) != pdTRUE) continue;
        size_t room = 0;
        uart_get_tx_buffer_free_size(LINK_UART, &room);
        if (room < m.len) {                          // no room: drop, never wait
            s_drop_pending = true;
            s_drop_total++;
            continue;
        }
        uart_write_bytes(LINK_UART, (const char *)m.data, m.len);
    }
}

void link_init(void)
{
    uart_driver_install(LINK_UART, 1024, 4096, 0, NULL, 0);
    uart_vfs_dev_use_driver(LINK_UART);
    s_queue = xQueueCreate(QUEUE_SLOTS, sizeof(link_msg_t));
    xTaskCreate(writer_task, "link_writer", 3072, NULL, 1, NULL);
    esp_log_set_vprintf(log_to_text);
}
