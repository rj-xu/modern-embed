/* Stage-3 Firmware: main application. */
#include "device.h"
#include "hbf.h"
#include "shared_info.h"
#include <stdint.h>

extern int hbf_selftest(void);

int main(void) {
    io_init();
    io_puts("[Firmware] stage3 start\n");

    if (SHARED_INFO->magic == SHARED_INFO_MAGIC) {
        io_puts("[Firmware] boot chain intact\n");
    } else {
        io_puts("[Firmware] warning: no shared info\n");
    }

    io_puts("[Firmware] running HBF self-test\n");
    int rc = hbf_selftest();
    if (rc == 0) {
        io_puts("[Firmware] HBF self-test PASS\n");
    } else {
        io_puts("[Firmware] HBF self-test FAIL\n");
    }

    io_puts("[Firmware] halt\n");
    io_exit(0u);
    for (;;) {
    }
}
