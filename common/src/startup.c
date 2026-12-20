/* Minimal Cortex-M7 startup: vector table + C runtime init.
 * Written in C with section attributes to avoid depending on a DFP's
 * Device:Startup component during the transition period.
 * Strongly recommend replacing with DFP-provided startup when the custom
 * SoC pack arrives. */
#include "device.h"
#include <stdint.h>

extern uint32_t _estack;
extern uint32_t __sidata;
extern uint32_t __sdata;
extern uint32_t __edata;
extern uint32_t __sbss;
extern uint32_t __ebss;

extern int main(void);

/* CMSIS system clock variable (normally supplied by system_<device>.c) */
uint32_t SystemCoreClock = SYSTEM_CLOCK_HZ;

void SystemCoreClockUpdate(void) {
    /* Fixed clock placeholder until the custom SoC clock driver arrives. */
    SystemCoreClock = SYSTEM_CLOCK_HZ;
}

/* Default handler: loop forever */
void Default_Handler(void) {
    for (;;) {
    }
}

/* Weak aliases for core exceptions; application may override */
void NMI_Handler(void) __attribute__((weak, alias("Default_Handler")));
void HardFault_Handler(void) __attribute__((weak, alias("Default_Handler")));
void MemManage_Handler(void) __attribute__((weak, alias("Default_Handler")));
void BusFault_Handler(void) __attribute__((weak, alias("Default_Handler")));
void UsageFault_Handler(void) __attribute__((weak, alias("Default_Handler")));
void SVC_Handler(void) __attribute__((weak, alias("Default_Handler")));
void DebugMon_Handler(void) __attribute__((weak, alias("Default_Handler")));
void PendSV_Handler(void) __attribute__((weak, alias("Default_Handler")));
void SysTick_Handler(void) __attribute__((weak, alias("Default_Handler")));

/* HBF IRQ handler (weak; hbf.c provides the strong implementation) */
void hbf_irq_handler(void) __attribute__((weak, alias("Default_Handler")));

void Reset_Handler(void) {
    uint32_t *src = &__sidata;
    uint32_t *dst = &__sdata;
    while (dst < &__edata) {
        /* The static analyzer models the linker-provided region symbols as
         * single objects, so it cannot prove that the copy stays inside
         * [__sdata, __edata). This is the canonical CMSIS startup pattern. */
        // NOLINTNEXTLINE(clang-analyzer-security.ArrayBound)
        *dst++ = *src++;
    }

    dst = &__sbss;
    while (dst < &__ebss) {
        // NOLINTNEXTLINE(clang-analyzer-security.ArrayBound)
        *dst++ = 0u;
    }

    SystemCoreClockUpdate();

    (void)main();
    for (;;) {
    }
}

typedef void (*vector_t)(void);

/* Vector table: 16 core vectors + 32 external IRQs.
 * HBF external IRQ 6 -> CMSIS IRQn 22 -> vector index 22.
 *
 * The initial MSP is the link-time address of _estack, so the table cannot be
 * initialized with a constant expression; cppcoreguidelines-interfaces-global-init
 * does not apply to a Cortex-M vector table. */
// NOLINTNEXTLINE(cppcoreguidelines-interfaces-global-init)
__attribute__((section(".isr_vector"), used)) const vector_t vector_table[48] = {
    (vector_t)&_estack, /*  0: MSP */
    Reset_Handler,      /*  1: Reset */
    NMI_Handler,        /*  2 */
    HardFault_Handler,  /*  3 */
    MemManage_Handler,  /*  4 */
    BusFault_Handler,   /*  5 */
    UsageFault_Handler, /*  6 */
    (vector_t)0,        /*  7 */
    (vector_t)0,        /*  8 */
    (vector_t)0,        /*  9 */
    (vector_t)0,        /* 10 */
    SVC_Handler,        /* 11 */
    DebugMon_Handler,   /* 12 */
    (vector_t)0,        /* 13 */
    PendSV_Handler,     /* 14 */
    SysTick_Handler,    /* 15 */
    /* External IRQs 0..31 (vector index 16..47) */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 16-19 */
    Default_Handler,
    Default_Handler, /* 20-21 */
    hbf_irq_handler, /* 22: HBF */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 23-26 */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 27-30 */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 31-34 */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 35-38 */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 39-42 */
    Default_Handler,
    Default_Handler,
    Default_Handler,
    Default_Handler, /* 43-46 */
    Default_Handler, /* 47 */
};
