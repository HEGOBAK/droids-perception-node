#pragma once
#include <stdint.h>
#define UART_NUM_0 0
int uart_read_bytes(int n, void *buf, uint32_t len, int ticks);
