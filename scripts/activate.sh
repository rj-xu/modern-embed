#!/usr/bin/env sh
# Unix activation: wire CMSIS-Toolbox / ATfE / Renode into PATH.
# Called by pixi for every task and shell.
#
# The tool versions are not known when this script runs (pixi applies
# [activation.env] afterwards), so the paths are resolved by
# scripts/toolchain_env.py, which scans .tools/ directly.

if [ -x "$(command -v python3)" ]; then
    PY=python3
else
    PY=python
fi

eval "$("$PY" "$PIXI_WORKSPACE_ROOT/scripts/toolchain_env.py" --shell)"
