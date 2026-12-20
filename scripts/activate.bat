@echo off
REM Windows activation: wire CMSIS-Toolbox / ATfE / Renode into PATH.
REM Called by pixi for every task and shell.
REM
REM The tool versions are not known when this script runs (pixi applies
REM [activation.env] afterwards), so the paths are resolved by
REM scripts/toolchain_env.py, which scans .tools/ directly.

for /f "usebackq tokens=1,* delims==" %%K in (`python "%PIXI_WORKSPACE_ROOT%\scripts\toolchain_env.py"`) do (
    if "%%K"=="PATH" (
        set "PATH=%%L;%PATH%"
    ) else (
        set "%%K=%%L"
    )
)
