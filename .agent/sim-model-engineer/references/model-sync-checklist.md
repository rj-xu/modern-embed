# 三模型同步检查表

用于在修改 HBF 寄存器后，确保固件、QEMU、Renode 三方一致。

## 步骤

### 1. 权威源

修改 `common/include/hbf_regs.h`。这是唯一真源。

### 2. QEMU 模型

**`qemu/device/hbf.h`** — 在枚举中加偏移：

```c
enum {
    HBF_REG_CTRL        = 0x00,
    /* ... */
    HBF_REG_NEWREG      = 0x54,   /* 新增 */
    HBF_REG_VERSION     = 0x50,
};
```

**`qemu/device/hbf.c`** — 三处都要改：

| 位置 | 改什么 |
|---|---|
| `hbf_mmio_read()` | `offset < sizeof(s->regs)` 已覆盖；确认新偏移在 `regs[]` 范围内 |
| `hbf_mmio_write()` 的 `switch (offset)` | 新增 `case HBF_REG_NEWREG:` 处理写入（只读寄存器要加进 RO 列表） |
| `hbf_complete()` | 若新寄存器影响命令语义，在此处理 |

注意：`regs[]` 数组大小是 `0x60` 字节（24 个 32 位寄存器）。新偏移超过
`0x5C` 时必须同时扩大数组。

### 3. Renode 模型

**`renode/peripheral/HBFController.cs`**：

```csharp
private enum Registers : long
{
    Control   = 0x00,
    /* ... */
    NewReg    = 0x54,   // 新增
    Version   = 0x50,
}
```

然后在构造函数中 `RegistersCollection.DefineRegister(Registers.NewReg)`。

只读寄存器用：
```csharp
.WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => value, name: "NEWREG")
```

写 1 清零（W1C）用：
```csharp
.WithFlag(0, FieldMode.WriteOneToClear, name: "DONE",
    writeCallback: (_, __) => { irqPending = false; UpdateIrq(); })
```

### 4. 驱动

在 `common/src/hbf.c` 增加访问函数，使用 `HBF_REG_*` 宏（不要写裸偏移）。

### 5. 自检

在 `firmware/src/hbf_selftest.c` 增加断言。

### 6. 验证

```bat
pixi run build-all
pixi run run-qemu
pixi run run-renode
```

两个模拟器的控制台输出必须**逐字一致**：

```
[BootROM] stage1 start
[Bootloader] stage2 start
[Firmware] stage3 start
[HBF] readback OK
[Firmware] HBF self-test PASS
```

### 7. 交叉核对（可选）

用 grep 对比偏移表：

```bat
Select-String -Path common\include\hbf_regs.h,qemu\device\hbf.h -Pattern "0x[0-9A-F]{2}u"
```

逐项确认两侧偏移集合相同。

## 中断号

三处必须一致：

| 位置 | 值 |
|---|---|
| `common/include/device.h` `HBF_IRQn` | 22 |
| QEMU `inject_hbf.py` 的 `qdev_get_gpio_in(nvic, 6)` | 外部中断 6 |
| Renode `hbf_m7.repl` 的 `-> nvic@6` | 外部中断 6 |
| `common/src/startup.c` 向量表下标 | 22 |

CMSIS `IRQn` = 16 + 外部中断索引。改动时四处一起改。
