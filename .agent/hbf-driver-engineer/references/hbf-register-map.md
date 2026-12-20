# HBF 寄存器映射（权威副本）

> 真正的唯一真源是 `common/include/hbf_regs.h`。本文件是给 agent 快速查阅的
> 人类可读镜像；**两者不一致时以头文件为准**，并请修正本文件。

## 基址

`HBF_REG_BASE = 0x40020000`

## 寄存器

| 偏移 | 名称 | 属性 | 说明 |
|---|---|---|---|
| `0x00` | `CTRL` | RW | `[0]EN` `[1]SW_RST`(写1自清) `[2]DMA_EN` `[3]GIE` |
| `0x04` | `STATUS` | RO | `[0]BUSY` `[1]READY` `[2]ERROR` `[8:15]ERR_CODE` |
| `0x08` | `CMD` | WO | 命令码，写入即触发 |
| `0x0C` | `ADDR_LO` | RW | 字节地址低 32 位 |
| `0x10` | `ADDR_HI` | RW | 字节地址高 32 位 |
| `0x14` | `LEN` | RW | 本次传输字节数 |
| `0x18` | `BLOCK_IDX` | RW | 擦除目标块号 |
| `0x20` | `DMA_SRC` | RW | DMA 源地址 |
| `0x24` | `DMA_DST` | RW | DMA 目的地址 |
| `0x28` | `DMA_LEN` | RW | DMA 长度 |
| `0x2C` | `DMA_CTRL` | RW | `[0]START` `[1]DIR`(0=mem→dev, 1=dev→mem) |
| `0x30` | `INT_EN` | RW | `[0]DONE` `[1]ERR` `[2]DMA_DONE` |
| `0x34` | `INT_STATUS` | W1C | 写 1 清除对应中断标志 |
| `0x40` | `ID` | RO | 厂商/设备 ID（模型中为 `0x48424631` = "HBF1"） |
| `0x44` | `CAPACITY` | RO | 总块数（模型中为 16384，即 64 MiB） |
| `0x48` | `PAGE_SIZE` | RO | `4096` |
| `0x4C` | `BLOCK_SIZE` | RO | `131072`（128 KiB） |
| `0x50` | `VERSION` | RO | `0x00010000` |

## 数据缓冲窗口

| 偏移 | 名称 | 大小 |
|---|---|---|
| `0x1000` | `BUF_A` | 4 KiB |
| `0x2000` | `BUF_B` | 4 KiB |

MMIO 区域总大小 `0x3000`。

## 命令码

| 值 | 名称 | 语义 |
|---|---|---|
| `0x00` | `NOP` | 空操作 |
| `0x01` | `READ` | 介质 → 缓冲；64 B 粒度 |
| `0x02` | `PROGRAM` | 缓冲 → 介质；4 KiB 顺序写 |
| `0x03` | `ERASE_BLK` | 擦除 `BLOCK_IDX` 指定的块 |
| `0x04` | `RESET` | 软复位 |
| `0x05` | `GET_STATUS` | 取状态 |
| `0x06` | `READ_ID` | 读 ID 寄存器 |
| `0x07` | `DMA_START` | 启动 DMA |

## 中断线

- CMSIS `IRQn` = **22**
- 外部中断索引 = **6**（`NVIC->ICER[1]` 位 6）
- QEMU：`qdev_get_gpio_in(nvic, 6)`
- Renode：`-> nvic@6`

## 注意

HBF 官方规范（OCP V0.7.0）是面向 UCIe 3.0 + AXI over UCIe 的 AI 数据中心方案，
**没有** MCU 寄存器模型。上表是工程近似，不是官方定义。等自研控制器寄存器手册
到位后，整体替换本表与三套模型。
