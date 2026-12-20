/* Shared NOLOAD region between boot stages (both Board and AN500 layouts
 * place this at a fixed RAM address; see shared_info section in linker scripts). */
#ifndef SHARED_INFO_H
#define SHARED_INFO_H

#include <stdint.h>

#define SHARED_INFO_MAGIC 0x48424653u /* "HBFS" */
#define SHARED_INFO_BASE  0x20001000u

typedef struct {
    uint32_t magic;
    uint32_t stage; /* 1=BootROM ran, 2=Bootloader ran */
    uint32_t firmware_addr;
    uint32_t firmware_size;
    uint32_t crc32;
} shared_info_t;

#define SHARED_INFO ((volatile shared_info_t *)SHARED_INFO_BASE)

#endif /* SHARED_INFO_H */
