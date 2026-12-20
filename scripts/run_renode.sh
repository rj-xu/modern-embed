#!/usr/bin/env sh
# Launch the three-stage firmware on Renode with GDB server on :3334.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RENODE="$ROOT/.tools/renode-1.15.0/renode"

[ -x "$RENODE" ] || { echo "[renode] not found; run 'pixi run bootstrap'"; exit 1; }

echo "[renode] launching three-stage boot, gdbserver on :3334"
cd "$ROOT/renode/scripts"
exec "$RENODE" --console --disable-gui -e "i @run_three_stage.resc"
