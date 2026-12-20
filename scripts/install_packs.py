#!/usr/bin/env python3
"""Install the CMSIS packs required to build modern-embed.

Two packs are needed:

  ARM::CMSIS       CMSIS-Core (core_cm7.h, cmsis_compiler.h, ...)
  ARM::Cortex_DFP  generic Cortex-M pseudo-devices (ARMCM7 device header,
                   startup and system files).  CMSIS 6 moved these out of
                   ARM::CMSIS; without this pack the `device: ARMCM7`
                   selection in the solution cannot be resolved.

The public index lives on www.keil.com but the pack binaries are served from
a CDN that is not always reachable; when that happens the script falls back
to downloading the .pack file straight from www.keil.com.

Usage:
    python scripts/install_packs.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLBOX_BIN = ROOT / ".tools" / "cmsis-toolbox-2.14.1" / "bin"
PACK_ROOT = ROOT / ".packs"
DOWNLOADS = ROOT / ".tools" / "downloads"

# (pack spec, fallback file name on www.keil.com)
PACKS = [
    ("ARM::CMSIS@^6.3.0", "ARM.CMSIS.6.4.0.pack"),
    ("ARM::Cortex_DFP@^1.2.0", "ARM.Cortex_DFP.1.2.0.pack"),
]

KEIL_BASE = "https://www.keil.com/pack"


def cpackget() -> str:
    """Locate cpackget: PATH first, then the local CMSIS-Toolbox."""
    found = shutil.which("cpackget")
    if found:
        return found
    for name in ("cpackget.exe", "cpackget"):
        candidate = TOOLBOX_BIN / name
        if candidate.exists():
            return str(candidate)
    raise SystemExit("[packs] cpackget not found; run 'pixi run bootstrap' first")


def run_cpackget(args: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    env["CMSIS_PACK_ROOT"] = str(PACK_ROOT)
    proc = subprocess.run(
        [cpackget(), *args], capture_output=True, text=True, env=env,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def download(url: str, dest: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "modern-embed/0.1"})
        with urllib.request.urlopen(req, timeout=180) as resp, dest.open("wb") as out:
            shutil.copyfileobj(resp, out)
        return True
    except Exception as exc:  # noqa: BLE001 - network failure is expected here
        print(f"[packs] download failed {url}: {exc}")
        if dest.exists():
            dest.unlink()
        return False


def already_installed(vendor: str, pack: str) -> bool:
    return any(PACK_ROOT.glob(f"{vendor}/{pack}/*/")) if PACK_ROOT.is_dir() else False


def install(spec: str, fallback_name: str) -> bool:
    vendor, pack = spec.split("::")[0], spec.split("@")[0].split("::")[1]
    if already_installed(vendor, pack):
        print(f"[packs] {spec} already installed")
        return True

    code, out = run_cpackget(["add", "-a", spec])
    if code == 0:
        print(f"[packs] installed {spec}")
        return True
    print(f"[packs] cpackget add {spec} failed (exit {code}); trying direct download")

    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    local = DOWNLOADS / fallback_name
    if not local.exists() and not download(f"{KEIL_BASE}/{fallback_name}", local):
        return False

    code, out = run_cpackget(["add", "-a", str(local)])
    if code == 0:
        print(f"[packs] installed {spec} from {local.name}")
        return True
    print(out.strip()[-800:])
    return False


def main() -> int:
    PACK_ROOT.mkdir(parents=True, exist_ok=True)
    failures = []
    for spec, fallback in PACKS:
        if not install(spec, fallback):
            failures.append(spec)
    if failures:
        raise SystemExit(f"[packs] failed to install: {', '.join(failures)}")
    print("[packs] all required packs present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
