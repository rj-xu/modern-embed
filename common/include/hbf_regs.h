/* HBF controller register map - SINGLE SOURCE OF TRUTH.
 *
 * Engineering approximation: OCP HBF V0.7.0 specifies UCIe/AXI for AI datacenter,
 * not an MCU MMIO block. This layout is a simplified controller-facing view.
 * All three simulation models (QEMU C device, Renode C# peripheral, HAPS RTL)
 * must mirror these offsets exactly.
 */
#ifndef HBF_REGS_H
#define HBF_REGS_H

#include <stdint.h>

#define HBF_REG_BASE 0x40020000u

/* Register offsets */
#define HBF_CTRL       0x00u /* [0]EN [1]SW_RST(W1P) [2]DMA_EN [3]GIE */
#define HBF_STATUS     0x04u /* RO: [0]BUSY [1]READY [2]ERROR [8:15]ERR_CODE */
#define HBF_CMD        0x08u /* WO: command code */
#define HBF_ADDR_LO    0x0Cu /* 32-bit LBA / byte address low */
#define HBF_ADDR_HI    0x10u /* byte address high */
#define HBF_LEN        0x14u /* transfer length in bytes */
#define HBF_BLOCK_IDX  0x18u /* erase block index */
#define HBF_DMA_SRC    0x20u
#define HBF_DMA_DST    0x24u
#define HBF_DMA_LEN    0x28u
#define HBF_DMA_CTRL   0x2Cu /* [0]START [1]DIR: 0=mem->dev, 1=dev->mem */
#define HBF_INT_EN     0x30u /* [0]DONE [1]ERR [2]DMA_DONE */
#define HBF_INT_STATUS 0x34u /* W1C */
#define HBF_ID         0x40u /* RO: vendor/device ID */
#define HBF_CAPACITY   0x44u /* RO: total blocks */
#define HBF_PAGE_SIZE  0x48u /* RO: 4096 */
#define HBF_BLOCK_SIZE 0x4Cu /* RO: bytes per block */
#define HBF_VERSION    0x50u /* RO */

#define HBF_BUF_A 0x1000u /* 4 KiB page buffer A */
#define HBF_BUF_B 0x2000u /* 4 KiB page buffer B */

/* Commands */
enum {
    HBF_CMD_NOP = 0x00u,
    HBF_CMD_READ = 0x01u,    /* media -> buffer; 64B granularity */
    HBF_CMD_PROGRAM = 0x02u, /* buffer -> media; 4KiB sequential write */
    HBF_CMD_ERASE_BLK = 0x03u,
    HBF_CMD_RESET = 0x04u,
    HBF_CMD_GET_STATUS = 0x05u,
    HBF_CMD_READ_ID = 0x06u,
    HBF_CMD_DMA_START = 0x07u,
};

/* CTRL bits */
#define HBF_CTRL_EN    (1u << 0)
#define HBF_CTRL_SWRST (1u << 1)
#define HBF_CTRL_DMAEN (1u << 2)
#define HBF_CTRL_GIE   (1u << 3)

/* STATUS bits */
#define HBF_STATUS_BUSY  (1u << 0)
#define HBF_STATUS_READY (1u << 1)
#define HBF_STATUS_ERROR (1u << 2)

/* INT bits */
#define HBF_INT_DONE     (1u << 0)
#define HBF_INT_ERR      (1u << 1)
#define HBF_INT_DMA_DONE (1u << 2)

#define HBF_MMIO(offset) (*(volatile uint32_t *)(HBF_REG_BASE + (offset)))
#define HBF_BUF(offset)  ((volatile uint8_t *)(HBF_REG_BASE + (offset)))

#endif /* HBF_REGS_H */
