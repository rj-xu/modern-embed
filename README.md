# modern-embed

现代化嵌入式 C 工程骨架：C23 + ARM CMSIS 6 + LLVM（Arm Toolchain for Embedded）+ pixi，
面向自研 **HBF（High Bandwidth Flash）控制器** 与 **Cortex-M7 单核**。

- 三阶段固件：**BootROM（boardroom）→ Bootloader → Firmware**
- 四平台编译产物：**Board（CMSIS-DAP 硬件）/ HAPS（FPGA）/ Renode / QEMU**
- 三种构建模式：**Debug / Release / Performance**
- 统一开发入口：**VSCode**（构建、烧录、调试）

## 1. 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 语言 | C23 | `language-C: c23`，用 `__STDC_VERSION__` 做特性探测 |
| 编译器 | Arm Toolchain for Embedded 20.1.0（LLVM/Clang + lld） | 旧的 `LLVM-embedded-toolchain-for-Arm` 已弃用 |
| 框架 | ARM CMSIS 6 / CMSIS-Toolbox 2.14 | `csolution` / `cbuild` / `cpackget` |
| 宿主环境 | pixi（prefix.dev） | 管理 cmake/ninja/python/pyOCD/GDB；CMSIS-Pack 仍由 `cpackget` 管 |
| 构建 | CMake + Ninja（由 `cbuild` 编排） | 生成 `compile_commands.json` 供 clangd 使用 |
| 仿真 | QEMU `mps2-an500`、Renode | 均为**功能级**，非周期精确 |
| 调试 | VSCode `Arm CMSIS Debugger`（`gdbtarget`） | Board 走 CMSIS-DAP@pyOCD，仿真/HAPS 走 GDB RSP |

> 名称纠偏：**VSCode 是 IDE，不是编译器**——实际编译器是 ATfE/Clang。
> 不存在 `cdebug` CLI——调试配置由 `*.cbuild-run.yml` + pyOCD 承载。
> "pixie" 实为 **pixi**，且只管宿主工具链环境。

## 2. 快速开始

```bat
pixi install                 :: 解析宿主环境
pixi run bootstrap           :: 下载并校验 CMSIS-Toolbox / ATfE / QEMU / Renode
pixi run packs-init          :: 初始化 CMSIS-Pack 索引（首次）
pixi run packs-add           :: 安装 ARM::CMSIS + ARM::Cortex_DFP
pixi run build-all           :: 构建 4 平台 × 3 模式 × 3 阶段 = 36 组上下文
pixi run code                :: 在 pixi 环境内启动 VSCode（继承 GDB 工具链 PATH）
```

项目类仓库应**提交 `pixi.lock`**；`.pixi/`、`.tools/`、`.packs/`、`out/` 已在 `.gitignore`。

## 3. 构建模式

在 `solution/hbf.csolution.yml` 的 `build-types` 中定义，参数内联在 `misc:`（避免 `--config=` 路径依赖）：

| 模式 | 优化 | 宏 | 说明 |
|---|---|---|---|
| Debug | `-O0 -g -gdwarf-5` | `DEBUG=1` | 断点/单步体验最好 |
| Release | `-Oz -ffunction-sections` + `--gc-sections` | `NDEBUG` | 最小体积（对应 ATfE `Osize.cfg`） |
| Performance | `-O3 -ffast-math -flto=full` | `NDEBUG,FAST_MATH=1` | 最大性能（对应 `Omax.cfg`+`OmaxLTO.cfg`） |

> **注意**：`Performance` 含 `-ffast-math`，破坏 IEEE 浮点合规，仅用于性能评估。
> 数值敏感代码请用 Release/Debug。ATfE 原始 cfg 文件保存在 `config/` 供参考。

三种模式都带 `-nostartfiles`：ATfE 的 bare-metal 驱动默认会把 picolibc 的
`crt0.o` 和 `libc.a` 拉进链接，而本项目自带 `common/src/startup.c`（向量表 +
`.data`/`.bss` 初始化）且 freestanding 无 libc，两套启动并存会符号冲突
（`__data_start` / `__bss_start` / `__tls_base` 等未定义）。

`--gc-sections` 用 `-Xlinker --gc-sections` 传给 lld：CMSIS-Toolbox 会把
`misc:` 的取值按逗号拆成一个个选项，`-Wl,--gc-sections` 会被拆成 `-Wl` 和
`--gc-sections`（前者缺参数、后者 clang 不认识）。

构建单个上下文：

```bat
set CONTEXT=Firmware.Debug+QEMU
pixi run build
```

> `pixi run build` / `pixi run database` 都带 `-r`。cbuild 把中间目录按"本次选择
> 的上下文在列表中的序号"编号（`tmp/1`、`tmp/2`…），换一组上下文就会复用旧
> CMake 缓存并报 `The source ... does not match the source ... used to generate
> cache`。`-r` 先清掉中间目录再重建。
> `pixi run build-all` 一次调用 cbuild 构建全部 36 组上下文，编号才不会中途漂移。

## 4. 平台与内存映射

| 平台 | CODE 区 | SRAM | 说明 |
|---|---|---|---|
| Board | `0x08000000` Flash | `0x20000000` | 真实 SoC，需 CMSIS-DAP 探针 |
| HAPS | `0x00000000` | `0x20000000` | FPGA 原型，按 AN500 映射设计 RTL |
| Renode | `0x00000000` | `0x20000000` | 功能仿真 |
| QEMU | `0x00000000` | `0x20000000` | `mps2-an500`，唯一官方 Cortex-M7 机器 |

三阶段在 AN500 CODE 区依次：BootROM `0x0`、Bootloader `0x10000`、Firmware `0x20000`。

SRAM 窗口 `0x20000000`–`0x20080000`（512 KB）由三个阶段按 linker script 切分：

| 阶段 | SRAM 区 | 容量 |
|---|---|---|
| BootROM | `0x20000000` | 4 KB |
| Bootloader | `0x20002000` | 56 KB |
| Firmware | `0x20010000` | 448 KB |

阶段跳转前必须校验目标向量表。`common/include/stage_jump.h` 的
`vector_table_valid()` 检查三件事：VTOR 基址 256 字节对齐、初始 MSP 落在
`common/include/device.h` 的 `SRAM_BASE`/`SRAM_END` 之间且 8 字节对齐、
复位入口是 Thumb 地址（bit 0 置位）。Bootloader 用**同一个函数**校验固件镜像，
不通过就拒绝跳转并停机。

> 这里不能用位掩码猜地址区间。早期写法 `(msp & 0x2FF80000u) != 0x20000000u`
> 只看 bit19–27 与 bit29，而固件的 `_estack = 0x20080000`（bit19 置位）必然
> 不匹配——Bootloader 的 `_estack = 0x20010000` 恰好通过，于是 Stage1→Stage2
> 正常、Stage2→Stage3 被静默拒绝。范围检查要写成区间比较。

自研 SoC 的 DFP/SVD 尚未提供，过渡期用 `ARM::CMSIS` + `ARM::Cortex_DFP` 的通用
`ARMCM7` 设备——CMSIS 6 把通用 Cortex-M 伪设备从 `ARM::CMSIS` 移到了独立的
`Cortex_DFP` pack，`core_cm7.h` 在 CMSIS 6 里也不再自带 `IRQn_Type`，
必须经设备头 `ARMCM7.h` 引入。所有厂商差异收敛在 `common/include/device.h`
与各 linker script，DFP 到位后只替换这两处。

## 5. 仿真

### QEMU

```bat
pixi run _fetch-qemu
qemu\build_qemu.bat          :: 下载源码→注入 HBF 设备→编译到 .tools\qemu
pixi run run-qemu            :: 三镜像 + semihosting + gdbstub :1234
pixi run run-qemu QEMU Debug run   :: 不等 GDB，直接跑完三阶段
```

`scripts/run_qemu.bat [target] [build] [gdb|run]` 优先用注入过 HBF 设备的
自建 QEMU（`.tools/qemu/qemu-system-arm.exe`）；找不到就回退到 PATH 上的
stock QEMU（`scoop install qemu`），并提示此时自检会 FAIL。

`qemu/` 下保存设备模型（`device/hbf.c/.h`）与补丁说明（`patches/`）。
`qemu/inject_hbf.py` 做版本稳健的源码注入（幂等）。

> **stock QEMU 与注入后 QEMU 的输出不同。** 未注入 HBF 设备时，
> `mps2-an500` 的 `0x40020000` 读回 0，输出是
> `[HBF] ID=0x00000000` → `[Firmware] HBF self-test FAIL`。
> 这是**预期行为**（设备不在模型里），不是固件缺陷；
> 只有注入 `qemu/device/hbf.c` 之后才会出现 `[HBF] readback OK` /
> `[Firmware] HBF self-test PASS`。三级启动链本身（三段 stage 标记 +
> `boot chain intact`）在 stock QEMU 上就能验证。

### Renode

```bat
pixi run bootstrap           :: 下载 Renode 便携版
pixi run run-renode          :: 加载三阶段 + GDB server :3334
pixi run test-renode         :: CI 自动测试（等待串口阶段标记）
```

`HBFController.cs` 通过 `include @` **热加载**，无需重编译 Renode。
寄存器偏移与 `hbf_regs.h` 严格对齐。

`pixi run bootstrap` 拉的是 **portable zip**（免安装、不需要管理员权限），
落盘为 `.tools/renode-1.15.0/bin/Renode.exe`。下载通道是
GitHub JSON API → 302 签名直链：企业代理通常直接阻断 `github.com`
与 `dl.renode.io`（CONNECT 502），但 `api.github.com` 多数情况下可达。
`scripts/fetch_tools.py` 会先用 API 列出该 release 的资产、按平台挑出
portable 包并校验字节数，再把签名直链交给 `scripts/parallel_download.py`
分块并发拉取。

Robot 运行器（`robotframework` / `psutil` / `pyyaml`）是 build 环境的
pypi 依赖，写在 `pixi.toml` 里而不是临时 pip 安装。Renode 自带的
`renode-test.bat` 依赖 Windows 的 `py` 启动器，它看不到 pixi 环境里的
Python，所以用 `scripts/run_renode_test.py` 直接驱动 Robot，并注入
Renode 关键字库需要的变量：

| 变量 | 作用 |
|---|---|
| `RENODEKEYWORDS` | `<renode>/tests/renode-keywords.robot` |
| `DIRECTORY` | `Renode.exe` 所在目录（关键字库从这里启动 remote server） |
| `PORT_NUMBER` | remote server 端口 |
| `RESULTS_DIRECTORY` | 快照/日志输出目录 |

> **robot 套件文件不能自己定义 `Setup`/`Teardown`**：本地关键字会**遮蔽**
> 关键字库里的同名关键字，于是 remote server 永远不会启动，报
> "No keyword with name 'Execute Command' found"。`renode/tests/boot_chain.robot`
> 直接 `Resource ${RENODEKEYWORDS}` 复用关键字库的 Setup/Teardown。
> 同理，`include @` / `LoadPlatformDescription @` 后面要用**绝对路径**——
> 这些路径是相对 Renode 进程的工作目录解析的，不是相对 robot 文件。

## 6. 调试（VSCode）

安装扩展：`Arm.vscode-cmsis-debugger`、`vscode-clangd`（见 `.vscode/extensions.json`）。
`.vscode/launch.json` 提供四个配置，统一 `gdbtarget` 类型：

| 配置名 | 后端 | 端口 |
|---|---|---|
| `HW: CMSIS-DAP (pyOCD)` | pyOCD | 3333 |
| `SIM: QEMU gdbstub` | QEMU 自带 | 1234 |
| `SIM: Renode GDB` | Renode | 3334 |
| `HAPS: external GDB bridge` | DS-5/TRACE32 桥 | 3335 |

流程示例（QEMU）：`pixi run run-qemu` → 在 VSCode 选 `SIM: QEMU gdbstub` → F5。
三阶段跳转可在 `main` / `jump_to_stage` / HBF ISR 下断点；跨阶段用
`add-symbol-file <next.elf> <base>` 切换符号。

板卡 CMSIS-DAP 接线：SWDIO/SWCLK/GND + nRESET/VREF，线长 <20cm。
冒烟命令：`pixi run -e debug list-probes`。

## 7. HBF 控制器

`common/include/hbf_regs.h` 是寄存器定义的**唯一真源**，QEMU C 设备、Renode C# 外设、
HAPS RTL 三套模型都必须镜像它的偏移。

HBF 官方规范（OCP V0.7.0，2026-08 发布）面向 UCIe 3.0 + AXI over UCIe、AI 数据中心，
**没有 MCU 寄存器模型**。本工程的 MMIO 布局（CTRL/STATUS/CMD/ADDR/DMA/IRQ + 两个 4KiB
页缓冲）是工程近似，语义贴近规范的 64B 读粒度、4KiB 顺序写、写前擦除。

## 8. 仿真精度分层（重要）

**QEMU 与 Renode 都不是 cycle-accurate。**

- QEMU 官方：TCG 功能仿真，`icount` 只是指令计数，"does not attempt to emulate how long
  an instruction would take on real hardware"。
- Renode 官方：functional simulator，CPU 用 MIPS 抽象；采用方 Silicon Labs 明确写
  "Renode is not cycle-accurate"。

| 能验证（QEMU/Renode） | 不能验证 |
|---|---|
| 寄存器编程模型、复位值、位域 | 真实带宽数值 |
| 数据搬运内容正确性、DMA 描述符逻辑 | 精确延迟、DMA 周期 |
| 中断是否触发/清除（逻辑） | 中断响应周期 |

精度分层：

| 层级 | 工具 | 用途 |
|---|---|---|
| Functional | QEMU、Renode | 寄存器/中断逻辑、驱动流程、CI smoke |
| Instruction/near-cycle | gem5、Nuclei Model、Fast Models | 粗粒度性能趋势（**注意**：gem5 主线无 M-profile） |
| **Cycle-accurate** | **Verilator / VCS RTL 仿真**、HAPS、FireSim | 周期级 latency、带宽、DMA 效率、中断延迟 |
| Gate-level/sign-off | 门级 SDF + STA | 建立/保持时间、时序收敛 |

若需要周期精确验证（可选扩展，未纳入默认交付）：
- HBF 控制器 RTL 用 **Verilator + cocotb** 建 cycle-accurate 测试台（开源可行，黄金参考）。
- 若持有 Cortex-M7 RTL 授权 → M7 + HBF 一起 Verilate，固件 ELF 载入仿真内存；
  否则固件用 zmu/QEMU 跑逻辑，HBF 用 Verilator 单独验，通过总线 trace 对齐。
- **Arm Cycle Models**（官方 M7 cycle+register accurate）已于 2022 年 EOL，新项目不宜依赖。
- HAPS 对 DUT 内部逻辑周期忠实，但环境时序不忠实，只作长 workload 交叉验证，
  **不作绝对带宽/延迟结论**。

## 9. 目录结构

```
AGENTS.md         仓库级 AI agent 指令（构建/验证/架构红线）
.agent/           CAF 风格 agent 定义、参考资料、可复用 skill
.vscode/          launch/tasks/settings/extensions
config/           ATfE 优化 cfg 参考（Omax/OmaxLTO/Osize）
scripts/          fetch_tools / download_atfe / build_all / lint / activate / launch_vscode / run_qemu / run_renode / haps_gdb_bridge.md
solution/         hbf.csolution.yml（4 target × 3 build）+ cbuild-set.yml
common/           include/ + src/：HBF 驱动、阶段跳转、启动代码
bootrom/  bootloader/  firmware/   各阶段 cproject + src + linker
qemu/             device/ + patches/ + inject_hbf.py + build_qemu.*
renode/           platform/ + peripheral/ + scripts/ + tests/
```

## 10. 代码质量

格式与静态检查由 `clang-format` / `clang-tidy` 把关，配置在仓库根的
`.clang-format` 与 `.clang-tidy`。统一入口是 `scripts/lint.py`：

```bat
pixi run format          :: 按 .clang-format 重写源文件
pixi run format-check    :: 只检查不重写（CI 用；不合规则非零退出）
pixi run tidy            :: clang-tidy 静态分析
pixi run lint            :: format-check + tidy 串起来
```

覆盖范围是固件源码（`common/`、`bootrom/`、`bootloader/`、`firmware/`），
`qemu/` 与 `renode/` 是 C/C# 仿真模型，各有自己的风格约定，不纳入本检查。

`pixi run tidy` 会把 `pixi run database` 在 `out/**` 下生成的全部
`compile_commands.json` 合并成一份数据库，未被任何上下文覆盖的源文件用等价参数
补齐兜底条目；这样 clang-tidy 不需要自己拼命令行（它在 Windows 上会把绝对路径
解析错），命令也能独立运行。兜底参数与 CMSIS-Toolbox 对 `ARMCM7` 设备生成的
参数一致（`armv7em-none-eabihf` / `fpv5-d16` / hard float）。

`pixi run database` 走 `cbuild setup --context-set`（由 `solution/cbuild-set.yml`
列出上下文）。**不要**用 `cbuild setup --active <target>`：那只处理 active
target-set 的第一个工程，编译数据库会缺 Bootloader/Firmware。

判定标准是 clang-tidy **实际打印出来的诊断条数**，不是它的退出码——退出码只统计
主文件里的诊断，头文件里的告警会被无声吞掉。同理 `--header-filter` 必须同时匹配
`/` 与 `\`（Windows 上 clang 打印的是反斜杠路径），否则 `common/include` 里的
问题全都看不见。

`.clang-tidy` 的取舍原则：真实缺陷必须告警并修代码；与嵌入式惯例冲突的规则用
`CheckOptions` 精调；只有与架构红线直接冲突的规则才整条排除，且在文件末尾注明原因。
注意 `Checks:` 用的是 YAML 折叠块（`>`），块内的 `#` 会被当成检查名，所有排除项
的说明注释必须写在块外。

## 11. AI agent 协作

- `AGENTS.md`——仓库级 agent 指令：技术栈、构建/验证命令、代码风格、
  架构红线（寄存器真源、阶段跳转、vendor 头隔离）、仿真精度约束。
  子目录若有同名文件，以最近的为准。
- `.agent/`——CAF（Claude Agent Framework）风格的 agent 定义：
  - `hbf-driver-engineer/`：HBF 驱动与寄存器映射
  - `boot-chain-engineer/`：三阶段启动链与阶段跳转
  - `sim-model-engineer/`：QEMU/Renode/HAPS 三方模型同步
  - `references/`：寄存器映射表、阶段跳转模板、模型同步检查清单
  - `skills/`：`add-hbf-register`、`triage-boot-failure`、`sync-sim-models`

新增 HBF 寄存器时，除改 `common/include/hbf_regs.h` 外，必须同步更新 QEMU C 模型、
Renode C# 模型与 HAPS RTL，并在提交信息中写明三者已同步。

## 12. 已知风险

- C23 在 CMSIS-Toolbox 2.14 仍在演进；标准库头覆盖需实测，必要时回退 C17 + 特性探测。
- 自研 SoC DFP/SVD 尚未提供；过渡期用 `ARM::CMSIS` + `ARM::Cortex_DFP` 的通用 `ARMCM7`
  设备（CMSIS 6 把通用 Cortex-M 伪设备移到了 `Cortex_DFP` pack）。
- HAPS 无 CMSIS-DAP 官方支持；需 RTL 引出 CoreSight DAP，桥接需实机验证。
- QEMU 补丁基于固定版本，升级需重做注入；仓库保存 patch 而非源码。
- ATfE 不含 GDB；`arm-none-eabi-gdb` 在 conda-forge 的可用性需实施时确认，备选 `gdb-multiarch`。
- 大体积工具链走 `artifacts.tools.arm.com`（CMSIS-Toolbox / ATfE 官方 CDN），
  用 `scripts/parallel_download.py` 分块并发拉取：单连接在部分代理下只有 ~15 KB/s，
  且长连接会被中途掐断。GitHub release 镜像不再作为首选源。
- 网络受限：企业代理会直接阻断 `github.com` / `dl.renode.io`（CONNECT 502）
  与 `download.qemu.org`（GET 超时）。Renode 已改走 GitHub JSON API 通道
  （`api.github.com` → 302 签名直链）绕开；**QEMU 源码目前仍无可用通道**，
  需要离线拷贝 `qemu-10.1.0.tar.xz` 到 `.tools/downloads/` 或换镜像。
- QEMU 需要从源码构建（`qemu/build_qemu.bat` 注入 HBF 设备模型），依赖
  **MinGW-w64 / `mingw32-make`**，pixi 环境里没有，需要单独安装 MSYS2。
  在此之前 `pixi run run-qemu` 不可用。
- ATfE 20.1.0 的目标运行库不在 `lib/clang/<ver>/lib/<triple>/`，而在
  `lib/clang-runtimes/arm-none-eabi/<multilib>/`（如 `armv7m_hard_fpv5_d16`），
  多重库按 CPU 命名而不是按架构命名。
- Windows 路径含中文/空格可能出问题；建议开启系统 UTF-8 支持。
