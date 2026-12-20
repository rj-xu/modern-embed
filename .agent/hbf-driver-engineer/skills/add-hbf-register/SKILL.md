---
name: add-hbf-register
description: Use when adding a new register to the HBF controller. Walks through the three-model synchronization (firmware, QEMU, Renode) and the self-test extension.
---

# 新增一个 HBF 寄存器

## 前置

- 已确认新寄存器的偏移、位域、读写属性、复位值。
- 已确认它不影响任何现有命令的语义（若影响，`hbf_complete()` 也要改）。

## 步骤

### 1. 权威源

在 `common/include/hbf_regs.h` 增加：

```c
#define HBF_REG_NEWREG    0x54u  /* [0]FLAG [1:7]VALUE */
```

若偏移超过 `0x5C`，同时扩大 QEMU 侧 `regs[]` 数组（当前 `0x60` 字节）。

### 2. QEMU 模型

`qemu/device/hbf.h`：枚举加 `HBF_REG_NEWREG = 0x54,`。

`qemu/device/hbf.c` 的 `hbf_mmio_write()` `switch` 加分支；只读寄存器加进
已有的 RO `case` 列表。

### 3. Renode 模型

`renode/peripheral/HBFController.cs`：`Registers` 枚举加 `NewReg = 0x54`，
构造函数加 `DefineRegister`。只读用 `FieldMode.Read` + `valueProviderCallback`；
W1C 用 `FieldMode.WriteOneToClear` + `writeCallback`。

### 4. 驱动

`common/include/hbf.h` / `common/src/hbf.c` 加访问函数，用 `HBF_REG_*` 宏。

### 5. 自检

`firmware/src/hbf_selftest.c` 加断言：写一个值 → 读回 → 比对 → 复位值校验。
注意该文件是 freestanding 构建，**没有 libc**：不要用 `memcmp`，
用文件内已有的 `bytes_equal()`。

### 6. 验证

```bat
pixi run format
pixi run tidy
pixi run build-all
pixi run run-qemu
pixi run run-renode
```

两个模拟器输出必须逐字一致。

## 交付说明

在最终报告中以表格列出新增/变更的偏移，并明确说明 QEMU 与 Renode 模型
已同步更新。
