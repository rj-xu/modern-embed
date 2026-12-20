/* QEMU HBF controller device model (engineering approximation).
 * Register offsets mirror common/include/hbf_regs.h exactly. */
#ifndef QEMU_HBF_H
#define QEMU_HBF_H

#include "hw/sysbus.h"
#include "qemu/timer.h"

#define TYPE_HBF_CTRL "hbf-ctrl"
OBJECT_DECLARE_SIMPLE_TYPE(HbfState, HBF_CTRL)

/* Register offsets (keep in sync with common/include/hbf_regs.h) */
enum {
    HBF_REG_CTRL        = 0x00,
    HBF_REG_STATUS      = 0x04,
    HBF_REG_CMD         = 0x08,
    HBF_REG_ADDR_LO     = 0x0C,
    HBF_REG_ADDR_HI     = 0x10,
    HBF_REG_LEN         = 0x14,
    HBF_REG_BLOCK_IDX   = 0x18,
    HBF_REG_DMA_SRC     = 0x20,
    HBF_REG_DMA_DST     = 0x24,
    HBF_REG_DMA_LEN     = 0x28,
    HBF_REG_DMA_CTRL    = 0x2C,
    HBF_REG_INT_EN      = 0x30,
    HBF_REG_INT_STATUS  = 0x34,
    HBF_REG_ID          = 0x40,
    HBF_REG_CAPACITY    = 0x44,
    HBF_REG_PAGE_SIZE   = 0x48,
    HBF_REG_BLOCK_SIZE  = 0x4C,
    HBF_REG_VERSION     = 0x50,
};

#define HBF_MMIO_SIZE   0x3000u
#define HBF_PAGE_SIZE   4096u
#define HBF_BUF_A_OFF   0x1000u
#define HBF_BUF_B_OFF   0x2000u

/* Commands */
enum {
    HBF_CMD_NOP       = 0x00,
    HBF_CMD_READ      = 0x01,
    HBF_CMD_PROGRAM   = 0x02,
    HBF_CMD_ERASE_BLK = 0x03,
    HBF_CMD_RESET     = 0x04,
    HBF_CMD_GET_STATUS= 0x05,
    HBF_CMD_READ_ID   = 0x06,
    HBF_CMD_DMA_START = 0x07,
};

struct HbfState {
    SysBusDevice parent_obj;
    MemoryRegion mmio;
    qemu_irq irq;

    uint32_t regs[0x60];
    uint8_t buf_a[HBF_PAGE_SIZE];
    uint8_t buf_b[HBF_PAGE_SIZE];

    QEMUTimer *timer;
    uint64_t delay_us;     /* simulated NAND delay; 0 = immediate */
    const char *backing_file;
    int fd;
    bool busy;
    uint32_t pending_int;
};

#endif /* QEMU_HBF_H */
