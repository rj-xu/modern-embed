#include "hbf.h"
#include "device.h"

/* Poll STATUS until DONE/ERROR, with a bounded spin count. */
int hbf_wait_done(uint32_t timeout_cycles) {
    for (uint32_t i = 0u; i < timeout_cycles; i++) {
        uint32_t st = HBF_MMIO(HBF_STATUS);
        if ((st & HBF_STATUS_ERROR) != 0u) {
            return -1;
        }
        if ((st & HBF_STATUS_BUSY) == 0u) {
            return 0;
        }
    }
    return -2; /* timeout */
}

void hbf_init(void) {
    HBF_MMIO(HBF_CTRL) = HBF_CTRL_SWRST;
    HBF_MMIO(HBF_CTRL) = HBF_CTRL_EN;
    HBF_MMIO(HBF_INT_EN) = HBF_INT_DONE | HBF_INT_ERR;
    HBF_MMIO(HBF_INT_STATUS) = 0xFFFFFFFFu; /* W1C clear */
}

uint32_t hbf_read_id(void) {
    HBF_MMIO(HBF_CMD) = HBF_CMD_READ_ID;
    if (hbf_wait_done(100000u) != 0) {
        return 0u;
    }
    return HBF_MMIO(HBF_ID);
}

int hbf_erase_block(uint32_t block_idx) {
    HBF_MMIO(HBF_BLOCK_IDX) = block_idx;
    HBF_MMIO(HBF_CMD) = HBF_CMD_ERASE_BLK;
    return hbf_wait_done(1000000u);
}

int hbf_program(uint32_t addr, const uint8_t *data, size_t len) {
    if (len == 0u || len > 4096u) {
        return -1;
    }
    volatile uint8_t *buf = HBF_BUF(HBF_BUF_A);
    for (size_t i = 0u; i < len; i++) {
        buf[i] = data[i];
    }
    HBF_MMIO(HBF_ADDR_LO) = addr;
    HBF_MMIO(HBF_ADDR_HI) = 0u;
    HBF_MMIO(HBF_LEN) = (uint32_t)len;
    HBF_MMIO(HBF_CMD) = HBF_CMD_PROGRAM;
    return hbf_wait_done(1000000u);
}

int hbf_read(uint32_t addr, uint8_t *data, size_t len) {
    if (len == 0u || len > 4096u) {
        return -1;
    }
    HBF_MMIO(HBF_ADDR_LO) = addr;
    HBF_MMIO(HBF_ADDR_HI) = 0u;
    HBF_MMIO(HBF_LEN) = (uint32_t)len;
    HBF_MMIO(HBF_CMD) = HBF_CMD_READ;
    if (hbf_wait_done(1000000u) != 0) {
        return -1;
    }
    volatile uint8_t *buf = HBF_BUF(HBF_BUF_A);
    for (size_t i = 0u; i < len; i++) {
        data[i] = buf[i];
    }
    return 0;
}

void hbf_irq_handler(void) {
    uint32_t status = HBF_MMIO(HBF_INT_STATUS);
    /* Acknowledge by writing 1 back (W1C) */
    HBF_MMIO(HBF_INT_STATUS) = status;
}
