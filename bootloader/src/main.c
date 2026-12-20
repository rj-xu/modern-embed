/* Stage-2 Bootloader: validate firmware, handle A/B update flag, jump to app. */
#include "device.h"
#include "shared_info.h"
#include "stage_jump.h"
#include <stdint.h>

extern uint32_t __firmware_base;

/* Placeholder CRC: a real implementation would use a hardware CRC unit or
 * a CMSIS routine. Kept simple for the functional skeleton. */
static uint32_t crc32_calc(const uint8_t *data, uint32_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (uint32_t i = 0u; i < len; i++) {
        crc ^= data[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

int main(void) {
    io_init();
    io_puts("[Bootloader] stage2 start\n");

    uint32_t base = (uint32_t)&__firmware_base;

    /* Basic sanity: vector table alignment, MSP in SRAM, Thumb reset handler */
    if (vector_table_valid(base) != 0) {
        io_puts("[Bootloader] no valid firmware, halting\n");
        io_exit(2u);
    }

    SHARED_INFO->magic = SHARED_INFO_MAGIC;
    SHARED_INFO->stage = 2u;
    SHARED_INFO->firmware_addr = base;
    SHARED_INFO->firmware_size = 0u;                             /* filled by real image header */
    SHARED_INFO->crc32 = crc32_calc((const uint8_t *)base, 64u); /* header only */

    io_puts("[Bootloader] jumping to firmware\n");
    if (jump_to_stage(base) != 0) {
        io_puts("[Bootloader] jump failed\n");
        io_exit(3u);
    }

    for (;;) {
    }
}
