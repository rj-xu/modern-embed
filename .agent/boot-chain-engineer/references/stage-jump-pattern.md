# 阶段跳转参考模式

> 权威实现：`common/src/stage_jump.c`。本文件解释「为什么这样写」，
> 便于修改时不破坏关键约束。

## 完整序列

```c
int jump_to_stage(uint32_t app_base)
{
    uint32_t sp = *(volatile uint32_t *)(app_base + 0u);   /* 向量表[0] = MSP */
    uint32_t pc = *(volatile uint32_t *)(app_base + 4u);   /* 向量表[1] = Reset_Handler */

    /* 1. 合法性校验 */
    if ((app_base & 0xFFu) != 0u)              return -1;  /* VTOR 需 128B 对齐 */
    if ((sp & 0x2FF80000u) != 0x20000000u)     return -1;  /* MSP 必须落在 SRAM */
    if ((pc & 0x1u) == 0u)                     return -1;  /* Reset_Handler 必须是 Thumb */

    /* 2. 关中断 + 清中断状态 */
    __disable_irq();
    SysTick->CTRL = 0u; SysTick->LOAD = 0u; SysTick->VAL = 0u;
    for (unsigned i = 0u; i < 8u; i++) {
        NVIC->ICER[i] = 0xFFFFFFFFu;   /* 禁用 */
        NVIC->ICPR[i] = 0xFFFFFFFFu;   /* 清 pending */
    }

    /* 3. 反初始化本阶段用过的外设（真实工程需在此补齐） */

    /* 4. 向量表重定位 */
    SCB->VTOR = app_base;

    /* 5. 回到特权 Thread 模式 */
    __set_CONTROL(0u);
    __DSB();
    __ISB();

    /* 6. 汇编尾跳 */
    __asm__ volatile(
        "msr msp, %0\n\t"
        "bx  %1\n\t"
        : : "r"(sp), "r"(pc) : "memory");

    return 0;  /* 不可达 */
}
```

## 关键点解释

### 为什么尾跳必须是汇编

`__set_MSP(sp)` 之后，C 函数的栈帧已经失效。C 编译器仍可能在其后生成
`pop {r4, pc}` 之类的指令，从一个无效的栈地址取值 → 行为未定义。

因此最后两条指令必须写成内联汇编：

```asm
msr msp, %0    ; %0 = 新的 MSP
bx  %1         ; %1 = Reset_Handler (Thumb 位已由校验保证)
```

`"memory"` clobber 告诉编译器内存可能被修改，禁止重排访存。

### 为什么用 `__asm__` 而不是 `asm`

本工程用严格 C23（`-std=c23`）。在严格 ISO C 模式下，clang 不接受 `asm`
关键字，必须用 `__asm__` / `__asm__ volatile`。同理，
`register uint32_t r0 __asm__("r0") = ...;` 这种寄存器变量也必须用
`__asm__`。

### 为什么先 `__set_CONTROL(0)`

CONTROL[1]=0 表示使用 MSP（而非 PSP），CONTROL[0]=0 表示特权模式。
某些路径下 bootloader 可能跑在 Thread 非特权态，切换前需显式恢复。

### NVIC 清理为什么要 8 个字

`NVIC->ICER[]` / `NVIC->ICPR[]` 各 32 位寄存器。M7 最多 240 个外部中断
（8 个寄存器 = 256 位），循环 8 次覆盖全部。

### VTOR 对齐

Cortex-M7 的 VTOR 最低有效位是 `[7:0]` 保留，硬件只取高位。
向量表大小 = (16 + 中断数) × 4 字节，32 个外部中断时为 192 字节，
按 256 字节对齐最安全。本工程三个阶段的基址（`0x0` / `0x10000` /
`0x20000` / `0x8000000` / `0x8020000`）都天然满足 256 字节对齐。

## shared_info 传递

BootROM 与 Bootloader 通过 `common/include/shared_info.h` 的
`volatile shared_info_t *`（固定地址 `0x20001000`）传递状态：

```c
SHARED_INFO->magic = SHARED_INFO_MAGIC;
SHARED_INFO->stage = 1u;
```

该地址必须落在各阶段 `.bss` 区间之间的**空隙**，否则后一阶段的 `.bss`
清零会把前一阶段写的内容抹掉。当前布局中 BootROM 用
`0x20000000+4K`，Bootloader 用 `0x20002000` 起，空隙正好是
`0x20001000..0x20002000`。
