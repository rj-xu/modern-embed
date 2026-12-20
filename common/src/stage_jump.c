#include "stage_jump.h"
#include "device.h"

typedef void (*app_entry_t)(void);

int jump_to_stage(uint32_t app_base) {
    uint32_t sp = *(volatile uint32_t *)(app_base + 0u);
    uint32_t pc = *(volatile uint32_t *)(app_base + 4u);

    /* Vector table sanity: VTOR alignment, MSP in SRAM, Thumb reset handler */
    if (vector_table_valid(app_base) != 0) {
        return -1;
    }

    /* 1. Disable all interrupts and clear pending state */
    __disable_irq();
    SysTick->CTRL = 0u;
    SysTick->LOAD = 0u;
    SysTick->VAL = 0u;
    for (unsigned i = 0u; i < 8u; i++) {
        NVIC->ICER[i] = 0xFFFFFFFFu;
        NVIC->ICPR[i] = 0xFFFFFFFFu;
    }

    /* 2. Relocate vector table */
    SCB->VTOR = app_base;

    /* 3. Switch to privileged Thread mode using MSP, then barrier */
    __set_CONTROL(0u);
    __DSB();
    __ISB();

    /* 4. Tail-jump in assembly: setting MSP invalidates the C stack, so the
     *    final two operations must be inline asm, not C statements. */
    __asm__ volatile("msr msp, %0\n\t"
                     "bx  %1\n\t"
                     :
                     : "r"(sp), "r"(pc)
                     : "memory");

    return 0; /* unreachable */
}
