# AGENTS.md — modern-embed

Repository-wide instructions for AI coding agents working on this project.
Complements `README.md` (written for humans) with the build/test/verification
specifics an agent needs. Nearest-file-wins applies: a nested `AGENTS.md`
overrides this one for files in its subtree.

## 1. Project overview

Firmware for a custom **Cortex-M7 single-core** SoC with a self-designed
**HBF (High Bandwidth Flash)** controller.

- **Language**: C23 (`language-C: c23` in CMSIS-Toolbox)
- **Compiler**: Arm Toolchain for Embedded (ATfE) 20.1.0 — LLVM/Clang + lld
- **Framework**: ARM CMSIS 6 via CMSIS-Toolbox (`csolution` / `cbuild` / `cpackget`)
- **Host env**: [pixi](https://pixi.sh) manages cmake/ninja/python/pyOCD/GDB;
  CMSIS-Pack deps still come from `cpackget`
- **IDE**: VSCode (`.vscode/`); the IDE is *not* the compiler

Three boot stages, four build targets:

| Stage | Role | Board addr | AN500 addr |
|---|---|---|---|
| `BootROM` (boardroom) | validate + hand off | `0x00000000` | `0x00000000` |
| `Bootloader` | validate firmware + jump | `0x08000000` | `0x00010000` |
| `Firmware` | app + HBF self-test | `0x08020000` | `0x00020000` |

| Target | Meaning | GDB port |
|---|---|---|
| `Board` | real SoC via CMSIS-DAP (pyOCD) | 3333 |
| `HAPS` | Synopsys FPGA prototype (external GDB bridge) | 3335 |
| `Renode` | functional simulation | 3334 |
| `QEMU` | functional simulation (`mps2-an500`) | 1234 |

Build types: `Debug` (`-O0 -g`), `Release` (`-Oz`), `Performance` (`-O3 -ffast-math -flto`).

## 2. Setup and build commands

Everything goes through pixi so the toolchain is reproducible.

```bat
pixi install                  :: resolve host env
pixi run bootstrap            :: download+verify CMSIS-Toolbox / ATfE / QEMU / Renode
pixi run packs-init           :: init CMSIS-Pack index (first run only)
pixi run packs-add            :: install ARM::CMSIS + ARM::Cortex_DFP packs
pixi run build-all            :: 4 targets x 3 build types = 12 contexts
pixi run code                 :: launch VSCode inside the pixi env
```

Single context (most common during development):

```bat
set CONTEXT=Firmware.Debug+QEMU
pixi run build
```

Other tasks: `pixi run database` (compile_commands.json), `pixi run clean`,
`pixi run format` / `format-check` / `tidy` / `lint` (code quality),
`pixi run run-qemu`, `pixi run run-renode`,
`pixi run -e debug list-probes` / `gdbserver-hw` / `flash-hw`.

**Do not** invoke `clang`, `cbuild`, `pyocd`, or `qemu-system-arm` directly from
a plain shell — they may be missing or the wrong version. Go through `pixi run`.

## 3. Code style

`clang-format` (`.clang-format`) is authoritative — run `pixi run format`
before committing; `pixi run format-check` verifies without rewriting.
`clang-tidy` (`.clang-tidy`) is the static-analysis gate: `pixi run tidy`.
`pixi run lint` runs both. All three are driven by `scripts/lint.py`.

The linter covers firmware sources only (`common/`, `bootrom/`, `bootloader/`,
`firmware/`). `qemu/` and `renode/` hold C/C# simulation models with their own
style conventions and are deliberately out of scope.

Conventions not expressible in the config:

- 4-space indent, no tabs; 100-column limit.
- Braces on the same line (`if (x) {`), matching `.clang-format` `BreakBeforeBraces: Attach`.
- `snake_case` for functions/variables/typedefs, `UPPER_SNAKE` for macros,
  `PascalCase` for struct tags.
- One declaration per line; no K&R parameter packing.
- Lowercase `u` suffix on integer literals (`0x40020000u`), matching CMSIS.
- **Never** include a vendor SDK header from business code. All device
  differences funnel through `common/include/device.h`.
- Prefer `static inline` in headers over separate `.c` files for tiny helpers.

`.clang-tidy` policy: real defects must be fixed in code, not suppressed.
Rules that clash with embedded practice are tuned via `CheckOptions`; only
rules that directly contradict an architecture rule are excluded outright, and
each such exclusion carries a comment stating why.

Two traps worth knowing before touching `.clang-tidy` / `scripts/lint.py`:

- The `Checks:` block is a YAML folded scalar (`>`), so a `#` comment **inside**
  it is parsed as a check name. Every exclusion rationale therefore lives in
  the comment block *below* the `Checks:` list.
- The header filter must accept both path separators (`[/\\]`). Clang prints
  Windows header paths with backslashes; a POSIX-only pattern silently drops
  every diagnostic inside `common/include`. The gate in `scripts/lint.py`
  therefore counts the diagnostics clang-tidy *prints* rather than trusting
  its exit code, which only covers the main file.

## 4. Architecture rules (do not violate)

1. **`common/include/hbf_regs.h` is the single source of truth** for HBF
   register offsets. The QEMU C device (`qemu/device/hbf.h`), the Renode C#
   peripheral (`renode/peripheral/HBFController.cs`) and any HAPS RTL must
   mirror it. Changing one means changing all three in the same commit.
2. **Stage handoff goes through `common/src/stage_jump.c`** (`jump_to_stage()`).
   Never hand-roll a VTOR/MSP switch elsewhere. The tail-jump must stay in
   inline asm because setting MSP invalidates the C stack.
3. **Business code must not touch vendor headers.** Only `device.h` may.
4. **`common/include/device.h` is the only file to change** when the custom SoC
   DFP/SVD arrives (plus the linker scripts).
5. Console output goes through `io_puts()` in `device.h`, which writes to both
   semihosting and the MMIO UART — do not call `printf` (no libc in freestanding).
6. **A stage may only jump to a target whose vector table passed
   `vector_table_valid()`** (`common/include/stage_jump.h`). It checks VTOR
   256-byte alignment, the initial MSP against the SRAM window
   (`SRAM_BASE`/`SRAM_END` in `common/include/device.h`) plus 8-byte
   alignment, and a Thumb reset address. Use the shared helper — do not
   re-implement the check with a bitmask: `(msp & 0x2FF80000u) != 0x20000000u`
   rejects the firmware's `_estack = 0x20080000` while accepting the
   bootloader's `0x20010000`, so Stage1→Stage2 works and Stage2→Stage3 is
   silently refused. An invalid image must be rejected, never jumped to.

## 5. Verification

Run these before declaring work done:

```bat
pixi run format-check    :: formatting
pixi run tidy            :: static analysis
pixi run build-all       :: all 36 contexts must build
```

`pixi run tidy` merges every `compile_commands.json` found under `out/**`
(generated by `pixi run database`) into one database and fills the files no
context covers with an equivalent fallback entry, so the command works
standalone and never lets clang-tidy synthesise its own command line. The
fallback mirrors the flags CMSIS-Toolbox generates for `ARMCM7`
(`armv7em-none-eabihf` / `fpv5-d16` / hard float).

`pixi run database` builds the three QEMU/Debug contexts, which yields one
`compile_commands.json` per project. Two CMSIS-Toolbox quirks are worth
remembering:

- `cbuild setup --context-set` reads `<solution-name>.cbuild-set.yml`
  (`solution/hbf.cbuild-set.yml`), **not** `cbuild-set.yml`. The wrong name is
  silently ignored and the tool falls back to the default context.
- cbuild numbers the intermediate directories by the position of a context in
  the selected list, so switching the context set makes the stale CMake
  caches collide ("does not match the source ... used to generate cache").
  Both `pixi run build` and `pixi run database` therefore pass `-r`.

Then exercise the platforms you touched:

```bat
pixi run run-qemu                                    :: QEMU: 3 stage markers
pixi run run-qemu QEMU Debug run                     :: same, without waiting for GDB
pixi run run-renode                                  :: Renode: same + gdbserver :3334
pixi run test-renode                                 :: Renode CI test (waits for UART markers)
```

Expected console markers, in order:

```
[BootROM] stage1 start
[Bootloader] stage2 start
[Firmware] stage3 start
[HBF] readback OK
[Firmware] HBF self-test PASS
```

On **stock** QEMU (`mps2-an500`, no injected HBF device) the last two lines
differ: the register block at `0x40020000` reads back 0, so the run ends with
`[HBF] ID=0x00000000` / `[Firmware] HBF self-test FAIL`. That is expected —
the device model is absent, not the firmware. The boot-chain markers
(`stage1/2/3 start`, `boot chain intact`) hold on stock QEMU.

Hardware (needs a CMSIS-DAP probe): `pixi run -e debug gdbserver-hw`, then
pick `HW: CMSIS-DAP (pyOCD)` in VSCode and press F5.

## 6. Simulation fidelity — important constraint

**QEMU and Renode are NOT cycle-accurate.** QEMU is TCG functional
simulation (`icount` only counts instructions); Renode is a functional ISS with
MIPS-abstracted time. They verify register/interrupt/driver *logic* only.

They must **not** be used to sign off real bandwidth, latency, DMA cycle counts
or interrupt-response cycles. For cycle-accurate numbers use Verilator on the
HBF RTL (see README §8). When writing a report or test, state the fidelity
level you actually validated.

## 7. Editing conventions

- Keep the three `cproject.yml` files and the `csolution.yml` in sync: a new
  source file goes into the right `groups:` list of its cproject.
- `solution/hbf.cbuild-set.yml` lists the contexts `cbuild setup --context-set`
  configures; keep it aligned with the `database` task in `pixi.toml`.
- `misc:` option strings are split on commas, so an option that legitimately
  contains a comma cannot be passed directly: `-Wl,--gc-sections` becomes
  `-Wl` + `--gc-sections`. Forward linker flags with clang's `-Xlinker`
  instead (`-Xlinker`, `--gc-sections`).
- Linker scripts are `*.ld.src` (preprocessed by cbuild). Adding a new memory
  region means updating **both** the `_board` and `_an500` variants.
- New linker symbols (`__bootloader_base`, `__firmware_base`) must be defined
  in every linker script that the stage links against.
- Do not commit `.tools/`, `.pixi/`, `.packs/`, `out/`, `tmp/`.
  **Do commit `pixi.lock`.**
- Python scripts are stdlib-only (no pip deps) so they run under any pixi env.
  (The Robot runner for the Renode test is a *pixi* dependency instead —
  `robotframework` / `psutil` / `pyyaml` in `pixi.toml`.)
- Prefer editing an existing file over creating a new one.

### Simulation-model traps (both cost a debugging round)

- **Console UART**: use `UART.CMSDK_APB_UART` in `renode/platform/hbf_m7.repl`,
  not `UART.PL011`. The firmware writes DR directly and never touches the
  control register, and PL011 drops every character while it is disabled
  ("Data Register Write Error: Transmitter not enabled"). The firmware
  enables the transmitter explicitly in `io_init()` (`common/include/device.h`),
  which also makes QEMU and Renode behave identically.
- **Renode memory regions**: a peripheral may not be registered inside a
  `Memory.MappedMemory` region — the APB window in the `.repl` must cover
  only addresses that no peripheral claims.
- **Renode register API**: `DefineRegister` takes a `long`. A C# enum with a
  `long` underlying type does *not* convert implicitly, so pass
  `(long)Registers.X`. `Array.Fill` does not exist in the .NET Framework 4.x
  runtime Renode embeds — use a loop.
- **Byte access**: the driver fills and reads the 4 KiB page buffer byte by
  byte. A Renode peripheral that only implements `IDoubleWordPeripheral`
  rejects those accesses ("Attempted Byte read isn't supported by the
  peripheral") — implement `IBytePeripheral` as well.
- **Robot suites**: a local `Setup`/`Teardown` keyword in the suite file
  *shadows* the one in `${RENODEKEYWORDS}`, so the Robot remote server never
  starts and every monitor keyword is "not found". Also use absolute paths in
  monitor commands (`include @`, `LoadPlatformDescription @`): they resolve
  against the Renode process' working directory, not the robot file's.

## 8. Commit / PR guidelines

- Conventional-ish prefix: `feat:`, `fix:`, `chore:`, `docs:`, `refactor:`.
- One logical change per commit; keep firmware, simulation-model, and
  toolchain changes separate.
- If you touch HBF register offsets, the commit message must state that the
  QEMU *and* Renode models were updated in lockstep.
- Never commit generated build output or downloaded toolchains.

## 9. Known gaps

- Custom SoC DFP/SVD does not exist yet; `ARM::CMSIS` + `ARM::Cortex_DFP`
  provide the generic `ARMCM7` pseudo-device as a placeholder. A DFP-provided
  startup will replace `common/src/startup.c`.
  Note CMSIS 6 moved the generic Cortex-M pseudo-devices out of `ARM::CMSIS`
  into `ARM::Cortex_DFP`, and `core_cm7.h` no longer defines `IRQn_Type` —
  the device header `ARMCM7.h` must be included instead. `device.h` handles
  this and is the only place that changes when the real DFP arrives.
- HAPS has no official CMSIS-DAP support — it needs a JTAG→GDB bridge
  (DSTREAM/DS-5 or TRACE32); see `scripts/haps_gdb_bridge.md`.
- `Performance` mode uses `-ffast-math` and breaks IEEE float compliance.
- `arm-none-eabi-gdb` availability in conda-forge needs confirming; fallback
  is `gdb-multiarch`.
- Large toolchain archives are fetched from `artifacts.tools.arm.com` with
  `scripts/parallel_download.py` (HTTP Range, stall detection, CRC check on
  the assembled archive). The GitHub release mirror is not used as the primary
  source: it gets cut mid-transfer behind some proxies.
- Network behind the corporate proxy: `github.com` and `dl.renode.io` are
  refused at CONNECT (502), `download.qemu.org` GET times out. `fetch_tools.py`
  therefore resolves Renode through the GitHub JSON API
  (`api.github.com` → 302 signed URL) and validates the byte count; the
  signed URL is handed to `parallel_download.py` so the range requests never
  touch the rate-limited API. **QEMU sources still have no reachable
  channel** — they must be copied in manually to `.tools/downloads/`.
