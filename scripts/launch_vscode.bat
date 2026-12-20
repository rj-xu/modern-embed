@echo off
REM Launch VSCode from inside the activated pixi environment so that
REM launch.json's "arm-none-eabi-gdb" and pyOCD resolve correctly.
REM Usage: pixi run code

where code >nul 2>nul
if errorlevel 1 (
  echo [launch] VSCode CLI 'code' not found in PATH. Install VSCode and enable 'code' command.
  exit /b 1
)
code "%PIXI_WORKSPACE_ROOT%"
