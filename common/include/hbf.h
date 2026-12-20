/* HBF controller driver API */
#ifndef HBF_H
#define HBF_H

#include "hbf_regs.h"
#include <stddef.h>
#include <stdint.h>

void hbf_init(void);
uint32_t hbf_read_id(void);
int hbf_erase_block(uint32_t block_idx);
int hbf_program(uint32_t addr, const uint8_t *data, size_t len);
int hbf_read(uint32_t addr, uint8_t *data, size_t len);
int hbf_wait_done(uint32_t timeout_cycles);

/* Interrupt handler to be wired into the vector table by the application */
void hbf_irq_handler(void);

#endif /* HBF_H */
