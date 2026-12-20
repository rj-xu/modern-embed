#!/usr/bin/env sh
# Download QEMU source, inject HBF device, configure and build to .tools/qemu/.
# Usage: qemu/build_qemu.sh [version]
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
VERSION=${1:-${QEMU_VERSION:-10.1.0}}
SRC="$ROOT/.tools/qemu-src-$VERSION"
OUT="$ROOT/.tools/qemu"
JOBS=${JOBS:-4}

if [ ! -d "$SRC" ]; then
  echo "[qemu] run 'pixi run _fetch-qemu' first"
  exit 1
fi

echo "[qemu] injecting HBF device into $SRC"
python3 "$ROOT/qemu/inject_hbf.py" "$SRC"

echo "[qemu] configuring"
mkdir -p "$OUT"
cd "$OUT"
"$SRC/configure" \
  --target-list=arm-softmmu \
  --disable-sdl --disable-gtk --disable-vnc \
  --disable-docs --enable-slirp

echo "[qemu] building with -j$JOBS"
make -j"$JOBS"

echo "[qemu] built: $OUT/qemu-system-arm"
"$OUT/qemu-system-arm" -M help | grep -i mps2-an500 || true
