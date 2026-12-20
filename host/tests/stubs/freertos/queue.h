#pragma once
#include <stdlib.h>
#include <string.h>
#include "FreeRTOS.h"
extern unsigned char g_q[64]; extern int g_q_len;
QueueHandle_t xQueueCreate(int n, int size);
int xQueueSend(QueueHandle_t q, const void *item, int ticks);
int xQueueReceive(QueueHandle_t q, void *item, int ticks);
