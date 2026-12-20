@echo off
REM Launch the three-stage firmware on QEMU mps2-an500 with gdbstub on :1234.
REM Use VSCode "SIM: QEMU gdbstub" configuration to attach.
REM
REM Usage: run_qemu.bat [target] [build] [mode]
REM   target : Board / HAPS / Renode / QEMU   (default QEMU)
REM   build  : Debug / Release / Performance  (default Debug)
REM   mode   : gdb (default, waits for a GDB client) | run (start immediately)
setlocal
set "ROOT=%~dp0.."
set "CFG=Debug"

if "%1"=="" (set "TARGET=QEMU") else (set "TARGET=%1")
if "%2"=="" (set "BUILD=%CFG%") else (set "BUILD=%2")
if /I "%3"=="run" (set "MODE=run") else (set "MODE=gdb")

set "BOOTROM=%ROOT%\out\BootROM\%TARGET%\%BUILD%\BootROM.elf"
set "BOOTLOADER=%ROOT%\out\Bootloader\%TARGET%\%BUILD%\Bootloader.elf"
set "FIRMWARE=%ROOT%\out\Firmware\%TARGET%\%BUILD%\Firmware.elf"

for %%F in ("%BOOTROM%" "%BOOTLOADER%" "%FIRMWARE%") do (
  if not exist "%%~F" (
    echo [qemu] missing %%~F
    echo [qemu] run 'pixi run build-all' first
    exit /b 1
  )
)

REM The HBF-injected build is preferred. A stock QEMU still boots the three
REM stages, but has no HBF device at 0x40020000, so the self-test ends with
REM "[HBF] ID=0x00000000" / "HBF self-test FAIL" - that is the missing model,
REM not a firmware bug.
set "INJECTED=%ROOT%\.tools\qemu\qemu-system-arm.exe"
if exist "%INJECTED%" (
  set "QEMU=%INJECTED%"
  set "HBF=1"
) else (
  set "QEMU=qemu-system-arm.exe"
  set "HBF=0"
)

where "%QEMU%" >nul 2>&1
if errorlevel 1 (
  echo [qemu] no qemu-system-arm.exe found.
  echo [qemu] options:
  echo [qemu]   1. build the HBF-injected QEMU:  qemu\build_qemu.bat
  echo [qemu]   2. install a stock QEMU:          scoop install qemu
  exit /b 1
)

if "%MODE%"=="run" (
  set "GDB="
) else (
  set "GDB=-S -gdb tcp::1234"
)

echo [qemu] target=%TARGET% build=%BUILD% mode=%MODE%
if "%HBF%"=="1" (
  echo [qemu] using HBF-injected QEMU
) else (
  echo [qemu] using stock QEMU - HBF self-test FAIL is expected, no device model
)
if "%MODE%"=="gdb" echo [qemu] gdbstub listening on tcp::1234
REM Kept on one line: an empty %GDB% would otherwise leave a blank argument.
"%QEMU%" -M mps2-an500 -serial stdio -display none -semihosting %GDB% -kernel "%BOOTROM%" -device loader,file="%BOOTLOADER%" -device loader,file="%FIRMWARE%"
endlocal
