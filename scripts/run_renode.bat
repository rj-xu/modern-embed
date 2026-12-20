@echo off
REM Launch the three-stage firmware on Renode with GDB server on :3334.
REM Use VSCode "SIM: Renode GDB" configuration to attach.
REM
REM Usage: run_renode.bat [target] [build]
setlocal
set "ROOT=%~dp0.."
set "CFG=Debug"

if "%1"=="" (set "TARGET=Renode") else (set "TARGET=%1")
if "%2"=="" (set "BUILD=%CFG%") else (set "BUILD=%2")

REM The portable package ships the launcher in bin\ (the MSI install puts
REM renode.exe in the package root); accept both layouts.
set "PORTABLE=%ROOT%\.tools\renode-1.15.0\bin\Renode.exe"
set "FLAT=%ROOT%\.tools\renode-1.15.0\renode.exe"
if exist "%PORTABLE%" (set "RENODE=%PORTABLE%") else (set "RENODE=%FLAT%")

if not exist "%RENODE%" (
  echo [renode] Renode not found. Run 'pixi run bootstrap' first.
  echo [renode] Expected: %ROOT%\.tools\renode-1.15.0\bin\Renode.exe
  exit /b 1
)

for %%F in ("%ROOT%\out\BootROM\%TARGET%\%BUILD%\BootROM.elf" ^
            "%ROOT%\out\Bootloader\%TARGET%\%BUILD%\Bootloader.elf" ^
            "%ROOT%\out\Firmware\%TARGET%\%BUILD%\Firmware.elf") do (
  if not exist "%%~F" (
    echo [renode] missing %%~F
    echo [renode] run 'pixi run build-all' first
    exit /b 1
  )
)

echo [renode] launching three-stage boot, gdbserver on :3334
pushd "%ROOT%\renode\scripts"
"%RENODE%" --console --disable-gui -e "i @run_three_stage.resc"
popd
endlocal
