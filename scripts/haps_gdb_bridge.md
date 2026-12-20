# HAPS 调试桥接配置说明

HAPS 是通用 FPGA 原型平台，承载的是你自己的可综合 RTL（Cortex-M7 + HBF 控制器）。
Synopsys 官方资料中**没有** Cortex-M7 裸机的现成参考设计，也**没有板载 CMSIS-DAP**。
HAPS 对外暴露的是 JTAG20 / MICTOR38 裸信号接口，由 DSTREAM+DS-5 或 TRACE32 连接。

## 1. 前提

1. 你的 SoC RTL 必须把 Cortex-M7 的 **CoreSight DAP/JTAG TAP** 引出到 HAPS 的
   JTAG20（2×10, 2.54mm）或 MICTOR38 接口。
2. 地址解码建议按 AN500 设计（CODE `0x00000000`、SRAM `0x20000000`、
   APB `0x40000000`、HBF `0x40020000`），这样 `+HAPS` 与 `+QEMU` 共用 linker script。
3. 若 HBF 地址不同，需单独写 `linker/*_haps.ld.src` 并在 cproject 的 `for-context: +HAPS` 下切换。

## 2. 构建产物

```bat
pixi run build-all
```

产物位于 `out/<Project>/HAPS/<Build>/`，每个阶段有 `elf / bin / map`。
大镜像可通过 Synopsys **UMRBus / CAPIM** 主机 API 写入 HAPS SDRAM，绕过较慢的 JTAG。

## 3. 调试链路（官方推荐路径）

```
GDB (VSCode) <--GDB RSP--> DS-5 gdbserver / TRACE32 GDB front-end <--JTAG--> HAPS CoreSight DAP
```

配置步骤（以 DSTREAM + DS-5 为例）：

1. 用 DSTREAM 连接 HAPS 的 JTAG20，给 HAPS 上电并加载 bitstream。
2. 启动 DS-5 的 gdbserver（或 `arm-none-eabi-gdb` + DS-5 提供的 RVI/以太网桥）：

   ```bat
   debugger_server --connect rvi://<DSTREAM-IP> --port 3335
   ```

3. 在 VSCode 选择 **`HAPS: external GDB bridge`** 配置（attach 到 `localhost:3335`）。
   该配置不自动 `load`——由桥接工具负责把 ELF 写入目标内存。

TRACE32 作 GDB 前端：在 TRACE32 中 `SYStem.Mode Up`、`SYStem.CPU CORTEX-M7`，
然后用其 GDB server 功能监听 3335。

## 4. 端口约定

| 平台 | GDB server 端口 |
|---|---|
| Board (CMSIS-DAP / pyOCD) | 3333 |
| Renode | 3334 |
| HAPS 桥 | 3335 |
| QEMU gdbstub | 1234 |

## 5. 精度说明

HAPS 对 DUT 内部逻辑是"周期忠实"的（一个 RTL 时钟沿对应一个 FPGA 时钟沿，FMR=1），
但**环境时序不忠实**：板载 Flash/DRAM/IO 的延迟不是目标芯片的时序，多 FPGA 分割还会
引入 TDM 复用延迟。因此：

- HAPS 适合：跑真实固件、长 workload、软硬件协同、相对趋势对比。
- HAPS **不适合**：ns 级延迟、GB/s 绝对带宽、精确中断周期数的验收。
- 周期级数字应以 RTL 仿真（Verilator）为准；ns 级 sign-off 由 STA/门级决定。

详见 README 的「仿真精度分层」章节。
