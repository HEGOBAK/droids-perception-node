#include "i2c_bus.h"
#include "driver/gpio.h"
#include "esp_rom_sys.h"

// Bus clear: if the board was reset in the middle of an I2C read, the IMU can still hold SDA low and the
// next boot sees NOT_FOUND / bus busy. Nine SCL pulses let it finish the byte and release SDA.
static void i2c_bus_clear(int sda, int scl)
{
    gpio_reset_pin(sda);
    gpio_reset_pin(scl);
    gpio_set_direction(sda, GPIO_MODE_INPUT);
    gpio_set_pull_mode(sda, GPIO_PULLUP_ONLY);
    gpio_set_direction(scl, GPIO_MODE_INPUT_OUTPUT_OD);
    gpio_set_pull_mode(scl, GPIO_PULLUP_ONLY);
    gpio_set_level(scl, 1);
    esp_rom_delay_us(10);
    for (int i = 0; i < 9 && gpio_get_level(sda) == 0; i++) {
        gpio_set_level(scl, 0); esp_rom_delay_us(10);
        gpio_set_level(scl, 1); esp_rom_delay_us(10);
    }
    gpio_reset_pin(sda);
    gpio_reset_pin(scl);
}

esp_err_t board_i2c_create(i2c_master_bus_handle_t *bus)
{
    i2c_bus_clear(41, 42);
    // Config I2C connection to the IMU
    i2c_master_bus_config_t bus_config = {
        .i2c_port = I2C_NUM_0,              // I2C Controller number 0
        .sda_io_num = 41,                   // GPIO numbers
        .scl_io_num = 42,                   // GPIO numbers
        .clk_source = I2C_CLK_SRC_DEFAULT,  // Clock source
        .glitch_ignore_cnt = 7,
    };

    return i2c_new_master_bus(&bus_config, bus);
}
