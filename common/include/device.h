/* Device adaptation layer: isolates vendor SDK / DFP differences.
 * When the custom SoC DFP arrives, only this file and the linker scripts
 * need to change - business code never includes a vendor header directly. */
#ifndef DEVICE_H
#define DEVICE_H

/* CMSIS 6 split the core headers from the device headers:
 *   - CMSIS/Core/Include/core_cm7.h  -> core peripherals only, no IRQn_Type
 *   - Device/ARMCM7/Include/ARMCM7.h -> IRQn_Type, __FPU_PRESENT, ... and
 *                                       it pulls core_cm7.h in itself.
 * The generic Cortex-M7 pseudo-device comes from pack ARM::Cortex_DFP.
 * When the custom SoC DFP lands, switch to its device header here - this
 * stays the single point of adaptation. */
#ifdef CMSIS_device_header
#    include CMSIS_device_header
#else
#    include "ARMCM7.h"
#endif

#include <stdint.h>

/* ---- SoC constants (engineering placeholders until DFP arrives) ---------- */
#define HBF_BASE    0x40020000u
#define HBF_IRQn    22 /* CMSIS IRQ number = 16 + external IRQ 6 */
#define HBF_EXT_IRQ 6  /* external IRQ index (Renode nvic@6, QEMU gpio 6) */

#define SYSTEM_CLOCK_HZ 250000000u

/* ---- SRAM window --------------------------------------------------------
 * Outer bound of the SoC SRAM, used to validate a stage vector table
 * (initial MSP). The three stages carve it up in the linker scripts:
 *   BootROM    0x20000000 +  4 KB
 *   Bootloader 0x20002000 + 56 KB
 *   Firmware   0x20010000 + 448 KB
 * Both Board and AN500 layouts share these sub-windows; the linker scripts
 * and this header must change together when the real DFP arrives. */
#define SRAM_BASE 0x20000000u
#define SRAM_SIZE 0x00080000u /* 512 KB */
#define SRAM_END  (SRAM_BASE + SRAM_SIZE)

/* ---- Console output ------------------------------------------------------
 * Two channels so all platforms see the same text:
 *   1) Semihosting SYS_WRITE0 (BKPT 0xAB): QEMU console with -semihosting,
 *      and real hardware via pyOCD semihosting.
 *   2) MMIO UART at 0x40004000, DR at offset 0: Renode's CMSDK_APB_UART and
 *      QEMU mps2-an500's CMSDK UART both accept a byte written here.
 * This lets the Renode Robot test wait on sysbus.uart0 reliably.
 *
 * Register layout is the ARM CMSDK APB UART (DATA 0x00, STATE 0x04,
 * CTRL 0x08, INTSTATUS 0x0C, BAUDDIV 0x10). The real SoC's UART may differ;
 * that is a device.h-only change (architecture rule 4). */
#define CONSOLE_UART_BASE 0x40004000u
#define UART0_DR          (*(volatile uint32_t *)(CONSOLE_UART_BASE + 0x00u))
#define UART0_CTRL        (*(volatile uint32_t *)(CONSOLE_UART_BASE + 0x08u))
#define UART0_CTRL_TX_EN  0x1u /* CTRL bit 0: transmitter enable */

/* Enable the console transmitter before the first character is written.
 * Renode's CMSDK_APB_UART comes out of reset with TX disabled and logs
 * "Data Register Write Error: Transmitter not enabled" for every byte,
 * while QEMU's model happens to enable TX at reset. Enabling it explicitly
 * makes both simulators behave the same. */
static inline void io_init(void) {
    UART0_CTRL = UART0_CTRL_TX_EN;
}

static inline void io_putc(char c) {
    UART0_DR = (uint32_t)c;
}

static inline void io_puts(const char *s) {
    /* Semihosting channel */
    register const char *r1 __asm__("r1") = s;
    register uint32_t r0 __asm__("r0") = 0x04u; /* SYS_WRITE0: r1 = NUL-terminated string */
    __asm__ volatile("bkpt 0xAB" : : "r"(r0), "r"(r1) : "memory");
    /* MMIO UART channel */
    while (*s != '\0') {
        UART0_DR = (uint32_t)*s++;
    }
}

static inline void io_exit(uint32_t code) {
    register uint32_t r0 __asm__("r0") = 0x18u; /* SYS_EXIT */
    register uint32_t r1 __asm__("r1") = code & 0x7fu;
    __asm__ volatile("bkpt 0xAB" : : "r"(r0), "r"(r1) : "memory");
}

#endif /* DEVICE_H */
