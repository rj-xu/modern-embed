---
name: sync-sim-models
description: Use when the firmware and a simulator disagree about HBF register behaviour, or when porting the HBF model to another simulator or a new QEMU version.
---

# 同步仿真模型 / 排查模型与固件不一致

## 场景 A：固件改了寄存器，模型没改

按 `references/model-sync-checklist.md` 逐步执行。要点：
三处偏移表（`hbf_regs.h` / `qemu/device/hbf.h` / `HBFController.cs`）
必须一致；QEMU 的 `regs[]` 数组长度也要够。

## 场景 B：仿真器与固件行为不符

### 1. 确认命令被识别

QEMU `hbf_mmio_write()` 的 `case HBF_REG_CMD:` → `hbf_start_cmd()`。
Renode `ExecuteCommand()` 的 `switch (cmd)`。

**命令码 0 被忽略**：QEMU 的 `hbf_start_cmd()` 会把 `cmd` 存进
`regs[HBF_REG_CMD/4]`，随后 `hbf_complete()` 再读出来做 switch ——
这条路径是通的，但如果 `CMD` 偏移写错（不是 `0x08`），switch 就落到
`default` 分支，静默无动作。

### 2. 确认完成语义

两个模型都是「立即完成」（`delay-us` 默认 0）。若固件在轮询 `BUSY`，
应看到 BUSY 置位后又清零。

Renode 的 `ExecuteCommand()` 里 `busy = true` 之后**立刻** `busy = false`，
所以固件轮询时可能直接看到 `!busy` → 判定完成。这是预期行为。

### 3. 确认中断

| 位置 | 检查 |
|---|---|
| `device.h` | `HBF_IRQn` = 22 |
| `inject_hbf.py` | `qdev_get_gpio_in(nvic, 6)` |
| `hbf_m7.repl` | `-> nvic@6` |
| `startup.c` | 向量表下标 22 → `hbf_irq_handler` |

Renode 的 C# 模型：`IRQ.Set(irqEnable && irqPending)`，
`irqEnable` 来自 `CTRL.GIE` 位 3。若固件只设了 `INT_EN.DONE` 而没设
`CTRL.GIE`，中断不会拉高。

### 4. 确认数据通路

- 读：`HBF_CMD_READ` → 数据落在 `BUF_A`（`0x1000`）。
- 写：先把数据写进 `BUF_A`，再 `HBF_CMD_PROGRAM`。
- 两个模型的 `LEN` 上限都是 4096。

### 5. 确认介质后端

| 模型 | 后端 |
|---|---|
| QEMU | 文件 `hbf_image.bin`（`backing-file` 属性），稀疏文件 |
| Renode | 内存数组 `media[64 MiB]`，初始全 `0xFF` |

QEMU 在 Windows 上**不支持**后端文件（`#ifndef _WIN32`），介质操作是
no-op —— 这会导致"写进去读回来是 0xFF"。在 Windows 上做读写回环测试
时，请用 Renode，或在 Linux/WSL 下跑 QEMU。

## 场景 C：QEMU 版本升级后模型失效

`qemu/inject_hbf.py` 用正则定位 NVIC 创建处并插入设备创建代码，
比 `git apply` 更耐版本差异。若仍失败：

1. 看 `hw/arm/mps2.c` 里 nvic 的创建语句实际形式，调整注入脚本的正则。
2. 确认 `hw/misc/meson.build` 已注册 `hbf.c`。
3. 确认 `hw/misc/Kconfig` 有 `config HBF`。

## 场景 D：Renode 加载报错

- `include @` 路径相对于 `.resc` 所在目录（`renode/scripts/`），
  所以是 `@../peripheral/HBFController.cs`。
- C# 类名 `Miscellaneous.HBFController`，命名空间必须匹配 `.repl` 中的
  `Miscellaneous.HBFController`。
- `IDoubleWordPeripheral` 要求 4 字节对齐访问；`WriteDoubleWord` 里对
  缓冲区的字节写入要处理非对齐情况。
