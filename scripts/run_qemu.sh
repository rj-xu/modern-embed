#!/usr/bin/env sh
# Launch the three-stage firmware on QEMU mps2-an500 with gdbstub on :1234.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
QEMU="$ROOT/.tools/qemu/qemu-system-arm"
TARGET=${1:-QEMU}
BUILD=${2:-Debug}

BOOTROM="$ROOT/out/BootROM/$TARGET/$BUILD/BootROM.elf"
BOOTLOADER="$ROOT/out/Bootloader/$TARGET/$BUILD/Bootloader.elf"
FIRMWARE="$ROOT/out/Firmware/$TARGET/$BUILD/Firmware.elf"

for f in "$BOOTROM" "$BOOTLOADER" "$FIRMWARE"; do
  [ -f "$f" ] || { echo "[qemu] missing $f; run 'pixi run build-all'"; exit 1; }
done
[ -x "$QEMU" ] || { echo "[qemu] not built; run qemu/build_qemu.sh"; exit 1; }

echo "[qemu] target=$TARGET build=$BUILD; gdbstub tcp::1234"
exec "$QEMU" -M mps2-an500 -serial stdio -display none -semihosting \
  -S -gdb tcp::1234 \
  -kernel "$BOOTROM" \
  -device loader,file="$BOOTLOADER" \
  -device loader,file="$FIRMWARE"
