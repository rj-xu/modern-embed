---
name: triage-boot-failure
description: Use when the three-stage boot chain fails to reach Firmware in QEMU or Renode. Walks the diagnostic path from console markers to vector table validation.
---

# 定位启动链失败

## 1. 看控制台最后一条标记

| 最后看到 | 说明 | 去哪查 |
|---|---|---|
| 什么都没有 | BootROM 都没跑起来 | 镜像没加载 / 复位向量不对 |
| `[BootROM] stage1 start` | BootROM 跑了，跳转失败 | `jump_to_stage()` 的校验 |
| `[Bootloader] stage2 start` | Bootloader 跑了，跳转失败 | 同上，或固件地址不对 |
| `[Firmware] stage3 start` | 三阶段都通了，问题在应用 | 往下看 |

## 2. 确认镜像加载正确

QEMU：

```bat
pixi run run-qemu
```

检查 `-kernel` 指向 BootROM ELF，两个 `-device loader,file=` 指向
Bootloader / Firmware ELF。ELF 按各自链接地址加载。

Renode：`.resc` 中加载顺序必须是 Firmware → Bootloader → BootROM
（**最后**加载的 ELF 决定初始 PC/VTOR 猜测），然后显式
`sysbus.cpu VectorTableOffset 0x0`。

## 3. 检查向量表合法性

`jump_to_stage()` 会校验三项，任一不满足就返回 -1：

| 检查 | 要求 | 怎么确认 |
|---|---|---|
| `app_base` 对齐 | 128B（实际用 256B） | `0x0` / `0x10000` / `0x20000` 天然满足 |
| MSP 在 SRAM | `0x20000000` 区间 | 看目标 linker script 的 `RAM` ORIGIN/LENGTH |
| Reset_Handler 为 Thumb | bit0 == 1 | 看目标 ELF 的向量表第 2 个字 |

在 GDB 里直接查：

```
(gdb) x/2xw 0x00010000
0x10000: 0x20002000   0x08000101
```

第一项应是目标阶段的栈顶，第二项低位应为 `1`。

## 4. 检查中断状态

跳转前必须清 NVIC pending。若固件里出现"莫名其妙的中断"，检查
`common/src/stage_jump.c` 的 `NVIC->ICER[]` / `NVIC->ICPR[]` 循环。

## 5. 检查 RAM 区重叠

三阶段的 `.bss` 区间不得重叠，否则后一阶段的清零会破坏前一阶段的状态：

| 区间 | 地址 |
|---|---|
| BootROM RAM | `0x20000000` + 4K |
| shared_info | `0x20001000` + 4K |
| Bootloader RAM | `0x20002000` + 56K |
| Firmware RAM | `0x20010000` + 448K |

在 GDB 里看符号：

```
(gdb) info symbols _estack
```

## 6. 断点调试

VSCode 里选对应仿真配置，`main` / `jump_to_stage` 下断点，单步过校验分支。

## 7. 记住保真度限制

QEMU 和 Renode 都是功能级仿真。若问题只在真机上出现（例如中断不来、
时序相关），功能级仿真**无法复现**，需要转向 RTL 仿真或实机测量。
