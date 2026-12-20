@echo off
REM Download QEMU source, inject HBF device, configure and build to .tools\qemu\.
REM Usage: qemu\build_qemu.bat [version]
setlocal
set "ROOT=%~dp0.."
set "VERSION=%1"
if "%VERSION%"=="" set "VERSION=%QEMU_VERSION%"
if "%VERSION%"=="" set "VERSION=10.1.0"
set "SRC=%ROOT%\.tools\qemu-src-%VERSION%"
set "OUT=%ROOT%\.tools\qemu"

if not exist "%SRC%" (
  echo [qemu] run 'pixi run _fetch-qemu' first
  exit /b 1
)

echo [qemu] injecting HBF device into %SRC%
python "%ROOT%\qemu\inject_hbf.py" "%SRC%"
if errorlevel 1 exit /b 1

echo [qemu] configuring
if not exist "%OUT%" mkdir "%OUT%"
pushd "%OUT%"
call "%SRC%\configure" --target-list=arm-softmmu --disable-sdl --disable-gtk --disable-vnc --disable-docs
if errorlevel 1 (popd & exit /b 1)

echo [qemu] building
mingw32-make -j%NUMBER_OF_PROCESSORS%
if errorlevel 1 (popd & exit /b 1)
popd

echo [qemu] built: %OUT%\qemu-system-arm.exe
endlocal
