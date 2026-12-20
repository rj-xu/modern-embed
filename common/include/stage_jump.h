/* Safe stage-to-stage handoff for Cortex-M7 */
#ifndef STAGE_JUMP_H
#define STAGE_JUMP_H

#include "device.h"
#include <stdint.h>

/* Cortex-M7 VTOR alignment: vector table must be 128-byte aligned minimum.
 * We require 256-byte alignment (32 external IRQ vector table size). */
#define VTOR_ALIGN_MASK 0x000000FFu

/* Validate the vector table at app_base.
 * Returns 0 when the table is usable, -1 otherwise:
 *   - VTOR base aligned to 256 bytes,
 *   - initial MSP inside the SoC SRAM window and 8-byte aligned
 *     (AAPCS requires an 8-byte aligned stack pointer),
 *   - reset handler is a Thumb address (bit 0 set).
 * A stage must reject an image whose table does not pass this check -
 * an invalid image is never a reason to jump. */
static inline int vector_table_valid(uint32_t app_base) {
    uint32_t sp = *(volatile uint32_t *)(app_base + 0u);
    uint32_t pc = *(volatile uint32_t *)(app_base + 4u);

    if ((app_base & VTOR_ALIGN_MASK) != 0u) {
        return -1;
    }
    if ((sp < SRAM_BASE) || (sp > SRAM_END) || ((sp & 7u) != 0u)) {
        return -1;
    }
    if ((pc & 1u) == 0u) {
        return -1;
    }
    return 0;
}

/* Validate vector table at app_base, then jump. Does not return on success.
 * Returns -1 if MSP or Reset_Handler is invalid. */
int jump_to_stage(uint32_t app_base);

#endif /* STAGE_JUMP_H */
