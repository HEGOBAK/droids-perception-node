// I2C wiring diagnostic: scan bus, then repeatedly read WHO_AM_I. Build: idf.py -B build_diag -DI2C_DIAG=1 build
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2c_master.h"
#include "../m2/i2c_bus.h"
#include "driver/gpio.h"

void app_main(void)
{
    for (int p = 41; p <= 42; p++) { gpio_reset_pin(p); gpio_set_direction(p, GPIO_MODE_INPUT); gpio_set_pull_mode(p, GPIO_FLOATING); }
    vTaskDelay(pdMS_TO_TICKS(50));
    printf("DIAG idle levels (no pullup) SDA41=%d SCL42=%d\n", gpio_get_level(41), gpio_get_level(42));
    gpio_set_pull_mode(41, GPIO_PULLUP_ONLY); gpio_set_pull_mode(42, GPIO_PULLUP_ONLY); vTaskDelay(pdMS_TO_TICKS(50));
    printf("DIAG idle levels (internal pullup) SDA41=%d SCL42=%d\n", gpio_get_level(41), gpio_get_level(42));
    gpio_reset_pin(41); gpio_reset_pin(42);
    i2c_master_bus_handle_t bus = NULL;
    printf("DIAG bus=%s\n", esp_err_to_name(board_i2c_create(&bus)));
    vTaskDelay(pdMS_TO_TICKS(500));
    while (1) {
        printf("DIAG scan:");
        for (int a = 0x08; a < 0x78; a++) if (i2c_master_probe(bus, a, 50) == ESP_OK) printf(" 0x%02X", a);
        printf("\n");
        for (int a = 0x68; a <= 0x69; a++) {
            i2c_device_config_t c = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = a, .scl_speed_hz = 50000};
            i2c_master_dev_handle_t d;
            if (i2c_master_bus_add_device(bus, &c, &d) != ESP_OK) continue;
            int ok = 0, bad = 0; uint8_t last = 0, reg = 0x75;
            for (int i = 0; i < 20; i++) {
                esp_err_t r = i2c_master_transmit_receive(d, &reg, 1, &last, 1, 100);
                if (r == ESP_OK) ok++; else bad++;
            }
            // separate write then read
            esp_err_t w = i2c_master_transmit(d, &reg, 1, 100), rr = i2c_master_receive(d, &last, 1, 100);
            printf("DIAG 0x%02X trx ok=%d bad=%d last=0x%02X | split w=%s r=%s val=0x%02X\n", a, ok, bad, last,
                   esp_err_to_name(w), esp_err_to_name(rr), last);
            i2c_master_bus_rm_device(d);
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
