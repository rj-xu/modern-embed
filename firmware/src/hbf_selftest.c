/* HBF controller functional self-test: read ID, erase, program, read back,
 * and exercise the interrupt path. Functional only (NOT cycle-accurate). */
#include "device.h"
#include "hbf.h"
#include "hbf_regs.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Freestanding build has no libc (AGENTS.md §4.5): implement the one byte
 * comparison we need instead of pulling in <string.h>. */
static bool bytes_equal(const uint8_t *a, const uint8_t *b, size_t len) {
    for (size_t i = 0u; i < len; i++) {
        if (a[i] != b[i]) {
            return false;
        }
    }
    return true;
}

static void put_hex(const char *prefix, uint32_t v) {
    io_puts(prefix);
    /* Minimal hex output via semihosting: emit one char at a time using
     * SYS_WRITEC (r1 = pointer to a single char). */
    const char hex[] = "0123456789ABCDEF";
    char s[9];
    s[8] = '\0';
    for (int i = 7; i >= 0; i--) {
        s[i] = hex[v & 0xFu];
        v >>= 4;
    }
    io_puts(s);
    io_puts("\n");
}

int hbf_selftest(void) {
    hbf_init();

    uint32_t id = hbf_read_id();
    put_hex("[HBF] ID=0x", id);
    if (id == 0u) {
        return -1;
    }

    if (hbf_erase_block(0u) != 0) {
        io_puts("[HBF] erase failed\n");
        return -2;
    }

    uint8_t tx[64];
    uint8_t rx[64];
    for (uint32_t i = 0u; i < sizeof(tx); i++) {
        tx[i] = (uint8_t)((i * 7u) + 3u);
    }
    if (hbf_program(0u, tx, sizeof(tx)) != 0) {
        io_puts("[HBF] program failed\n");
        return -3;
    }
    if (hbf_read(0u, rx, sizeof(rx)) != 0) {
        io_puts("[HBF] read failed\n");
        return -4;
    }
    if (!bytes_equal(tx, rx, sizeof(tx))) {
        io_puts("[HBF] readback mismatch\n");
        return -5;
    }
    io_puts("[HBF] readback OK\n");

    /* Interrupt path: enable global IRQ, trigger a read, ISR clears W1C. */
    HBF_MMIO(HBF_CTRL) |= HBF_CTRL_GIE;
    __enable_irq();
    if (hbf_read(0u, rx, sizeof(rx)) != 0) {
        io_puts("[HBF] irq-path read failed\n");
        return -6;
    }
    io_puts("[HBF] IRQ path OK\n");

    return 0;
}
