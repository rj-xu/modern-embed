/* QEMU HBF controller device model - functional approximation.
 * NOT cycle-accurate: the QEMUTimer simulates a configurable NAND delay,
 * but QEMU has no cycle model (see README "仿真精度分层"). */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "hw/sysbus.h"
#include "hw/irq.h"
#include "migration/vmstate.h"
#include "qemu/module.h"
#include "hbf.h"

#ifndef _WIN32
#include <fcntl.h>
#include <unistd.h>
#endif

/* ---- Backing store: sparse file emulating NAND media -------------------- */
static void hbf_backing_init(HbfState *s)
{
    s->fd = -1;
    if (!s->backing_file || !*s->backing_file) {
        return;
    }
#ifndef _WIN32
    s->fd = open(s->backing_file, O_RDWR | O_CREAT, 0644);
    if (s->fd < 0) {
        qemu_log_mask(LOG_GUEST_ERROR, "hbf: cannot open backing file %s\n",
                      s->backing_file);
    }
#else
    qemu_log_mask(LOG_GUEST_ERROR, "hbf: backing file not supported on Windows\n");
#endif
}

static void hbf_backing_read(HbfState *s, uint64_t offset, uint8_t *buf, size_t len)
{
    memset(buf, 0xFF, len); /* erased NAND reads as 0xFF */
#ifndef _WIN32
    if (s->fd >= 0) {
        if (pread(s->fd, buf, len, (off_t)offset) != (ssize_t)len) {
            memset(buf, 0xFF, len);
        }
    }
#endif
}

static void hbf_backing_write(HbfState *s, uint64_t offset, const uint8_t *buf, size_t len)
{
#ifndef _WIN32
    if (s->fd >= 0) {
        if (pwrite(s->fd, buf, len, (off_t)offset) != (ssize_t)len) {
            qemu_log_mask(LOG_GUEST_ERROR, "hbf: backing write failed\n");
        }
    }
#endif
}

/* ---- Interrupt --------------------------------------------------------- */
static void hbf_update_irq(HbfState *s)
{
    bool level = (s->regs[HBF_REG_INT_EN / 4] & s->pending_int) != 0u;
    qemu_set_irq(s->irq, level ? 1 : 0);
}

/* ---- Command completion timer ------------------------------------------ */
static void hbf_complete(void *opaque)
{
    HbfState *s = HBF_CTRL(opaque);
    s->busy = false;
    s->regs[HBF_REG_STATUS / 4] &= ~1u; /* clear BUSY */

    uint32_t cmd = s->regs[HBF_REG_CMD / 4];
    uint64_t addr = ((uint64_t)s->regs[HBF_REG_ADDR_HI / 4] << 32) |
                    s->regs[HBF_REG_ADDR_LO / 4];
    uint32_t len = s->regs[HBF_REG_LEN / 4];
    if (len > HBF_PAGE_SIZE) {
        len = HBF_PAGE_SIZE;
    }

    switch (cmd) {
    case HBF_CMD_READ:
        hbf_backing_read(s, addr, s->buf_a, len);
        s->pending_int |= 1u; /* DONE */
        break;
    case HBF_CMD_PROGRAM:
        hbf_backing_write(s, addr, s->buf_a, len);
        s->pending_int |= 1u;
        break;
    case HBF_CMD_ERASE_BLK: {
        uint32_t blk = s->regs[HBF_REG_BLOCK_IDX / 4];
        uint32_t block_size = s->regs[HBF_REG_BLOCK_SIZE / 4];
        if (block_size == 0u) {
            block_size = 128u * 1024u;
        }
        uint8_t *zeros = g_malloc(block_size);
        memset(zeros, 0xFF, block_size);
        hbf_backing_write(s, (uint64_t)blk * block_size, zeros, block_size);
        g_free(zeros);
        s->pending_int |= 1u;
        break;
    }
    case HBF_CMD_READ_ID:
        s->regs[HBF_REG_ID / 4] = 0x48424631u; /* "HBF1" */
        s->pending_int |= 1u;
        break;
    case HBF_CMD_GET_STATUS:
        s->pending_int |= 1u;
        break;
    default:
        break;
    }

    hbf_update_irq(s);
}

static void hbf_start_cmd(HbfState *s, uint32_t cmd)
{
    s->regs[HBF_REG_CMD / 4] = cmd;
    s->busy = true;
    s->regs[HBF_REG_STATUS / 4] |= 1u;  /* BUSY */
    s->regs[HBF_REG_STATUS / 4] &= ~2u; /* clear READY */

    if (s->delay_us == 0u) {
        hbf_complete(s);
    } else {
        timer_mod(s->timer, qemu_clock_get_us(QEMU_CLOCK_VIRTUAL) + s->delay_us);
    }
}

/* ---- MMIO ops ----------------------------------------------------------
 * The page buffers are byte addressable and the driver fills and reads them
 * byte by byte (hbf_program()/hbf_read() in common/src/hbf.c), so the buffer
 * paths below are byte granular. The region itself accepts 1..4 byte accesses
 * (.valid below); a multi-byte access to a buffer returns/keeps the addressed
 * byte only. */
static uint64_t hbf_mmio_read(void *opaque, hwaddr offset, unsigned size)
{
    HbfState *s = HBF_CTRL(opaque);
    uint64_t ret = 0;

    if (offset >= HBF_BUF_A_OFF && offset < HBF_BUF_A_OFF + HBF_PAGE_SIZE) {
        return s->buf_a[offset - HBF_BUF_A_OFF];
    }
    if (offset >= HBF_BUF_B_OFF && offset < HBF_BUF_B_OFF + HBF_PAGE_SIZE) {
        return s->buf_b[offset - HBF_BUF_B_OFF];
    }

    if (offset < sizeof(s->regs)) {
        ret = s->regs[offset / 4];
    }
    return ret;
}

static void hbf_mmio_write(void *opaque, hwaddr offset, uint64_t value, unsigned size)
{
    HbfState *s = HBF_CTRL(opaque);

    if (offset >= HBF_BUF_A_OFF && offset < HBF_BUF_A_OFF + HBF_PAGE_SIZE) {
        s->buf_a[offset - HBF_BUF_A_OFF] = (uint8_t)value;
        return;
    }
    if (offset >= HBF_BUF_B_OFF && offset < HBF_BUF_B_OFF + HBF_PAGE_SIZE) {
        s->buf_b[offset - HBF_BUF_B_OFF] = (uint8_t)value;
        return;
    }

    switch (offset) {
    case HBF_REG_CTRL:
        if (value & 2u) { /* SW_RST */
            memset(s->regs, 0, sizeof(s->regs));
            s->regs[HBF_REG_PAGE_SIZE / 4] = HBF_PAGE_SIZE;
            s->regs[HBF_REG_BLOCK_SIZE / 4] = 128u * 1024u;
            s->pending_int = 0u;
            hbf_update_irq(s);
        } else {
            s->regs[HBF_REG_CTRL / 4] = (uint32_t)value;
        }
        break;
    case HBF_REG_INT_STATUS:
        s->pending_int &= ~(uint32_t)value; /* W1C */
        hbf_update_irq(s);
        break;
    case HBF_REG_CMD:
        hbf_start_cmd(s, (uint32_t)value);
        break;
    case HBF_REG_STATUS:
    case HBF_REG_ID:
    case HBF_REG_CAPACITY:
    case HBF_REG_PAGE_SIZE:
    case HBF_REG_BLOCK_SIZE:
    case HBF_REG_VERSION:
        /* read-only */
        break;
    default:
        if (offset < sizeof(s->regs)) {
            s->regs[offset / 4] = (uint32_t)value;
        }
        break;
    }
}

static const MemoryRegionOps hbf_ops = {
    .read = hbf_mmio_read,
    .write = hbf_mmio_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 4 },
};

/* ---- QOM --------------------------------------------------------------- */
static void hbf_reset(DeviceState *dev)
{
    HbfState *s = HBF_CTRL(dev);
    memset(s->regs, 0, sizeof(s->regs));
    memset(s->buf_a, 0xFF, sizeof(s->buf_a));
    memset(s->buf_b, 0xFF, sizeof(s->buf_b));
    s->regs[HBF_REG_STATUS / 4] = 2u;       /* READY */
    s->regs[HBF_REG_PAGE_SIZE / 4] = HBF_PAGE_SIZE;
    s->regs[HBF_REG_BLOCK_SIZE / 4] = 128u * 1024u;
    s->regs[HBF_REG_CAPACITY / 4] = 16384u; /* 64 MiB */
    s->regs[HBF_REG_ID / 4] = 0x48424631u;
    s->regs[HBF_REG_VERSION / 4] = 0x00010000u;
    s->busy = false;
    s->pending_int = 0u;
}

static void hbf_realize(DeviceState *dev, Error **errp)
{
    HbfState *s = HBF_CTRL(dev);
    SysBusDevice *sbd = SYS_BUS_DEVICE(dev);

    memory_region_init_io(&s->mmio, OBJECT(s), &hbf_ops, s, "hbf-mmio", HBF_MMIO_SIZE);
    sysbus_init_mmio(sbd, &s->mmio);
    sysbus_init_irq(sbd, &s->irq);

    s->timer = timer_new_us(QEMU_CLOCK_VIRTUAL, hbf_complete, s);
    hbf_backing_init(s);
}

static void hbf_unrealize(DeviceState *dev)
{
    HbfState *s = HBF_CTRL(dev);
    if (s->timer) {
        timer_free(s->timer);
    }
#ifndef _WIN32
    if (s->fd >= 0) {
        close(s->fd);
    }
#endif
}

static Property hbf_properties[] = {
    DEFINE_PROP_UINT64("delay-us", HbfState, delay_us, 0u),
    DEFINE_PROP_STRING("backing-file", HbfState, backing_file),
    DEFINE_PROP_END_OF_LIST(),
};

static void hbf_class_init(ObjectClass *klass, void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    dc->realize = hbf_realize;
    dc->unrealize = hbf_unrealize;
    dc->reset = hbf_reset;
    dc->desc = "HBF (High Bandwidth Flash) controller approximation";
    device_class_set_props(dc, hbf_properties);
}

static const TypeInfo hbf_info = {
    .name = TYPE_HBF_CTRL,
    .parent = TYPE_SYS_BUS_DEVICE,
    .instance_size = sizeof(HbfState),
    .class_init = hbf_class_init,
};

static void hbf_register_types(void)
{
    type_register_static(&hbf_info);
}
type_init(hbf_register_types)
