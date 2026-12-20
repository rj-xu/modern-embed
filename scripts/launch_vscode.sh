#!/usr/bin/env sh
# Launch VSCode from inside the activated pixi environment so that
# launch.json's "arm-none-eabi-gdb" and pyOCD resolve correctly.
# Usage: pixi run code

if ! command -v code >/dev/null 2>&1; then
  echo "[launch] VSCode CLI 'code' not found in PATH. Install VSCode and enable 'code' command."
  exit 1
fi
exec code "$PIXI_WORKSPACE_ROOT"
