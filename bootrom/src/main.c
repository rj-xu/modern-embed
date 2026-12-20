/* Stage-1 BootROM (boardroom): minimal validation then jump to Bootloader. */
#include "device.h"
#include "shared_info.h"
#include "stage_jump.h"
#include <stdint.h>

/* Link-time absolute symbol set by the linker script (0x08000000 on Board,
 * 0x00010000 on AN500 targets). Its address IS the bootloader base. */
extern uint32_t __bootloader_base;

int main(void) {
    io_init();
    io_puts("[BootROM] stage1 start\n");

    SHARED_INFO->magic = SHARED_INFO_MAGIC;
    SHARED_INFO->stage = 1u;

    uint32_t base = (uint32_t)&__bootloader_base;
    if (jump_to_stage(base) != 0) {
        io_puts("[BootROM] invalid bootloader vector table\n");
        io_exit(1u);
    }

    for (;;) {
    } /* never returns */
}
