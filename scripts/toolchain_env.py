#!/usr/bin/env python3
"""Compute the toolchain environment for modern-embed.

The CMSIS-Toolbox binaries live under .tools/<name>-<version>/, but the
version is only known at activation time.  pixi applies `[activation.env]`
*after* the activation scripts run, so a shell script cannot interpolate
`%CMSIS_TOOLBOX_VERSION%`.  This helper discovers the installed tools by
scanning .tools/ and prints the resulting environment as KEY=VALUE lines.

Usage:
    python scripts/toolchain_env.py            # KEY=VALUE lines
    python scripts/toolchain_env.py --shell    # export KEY=VALUE lines
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / ".tools"


def find_tool_dir(prefix: str) -> Path | None:
    """Return the newest .tools/<prefix>-<version> directory, if any."""
    if not TOOLS.is_dir():
        return None
    matches = sorted(
        (p for p in TOOLS.glob(f"{prefix}-*") if p.is_dir()),
        key=lambda p: p.name,
        reverse=True,
    )
    return matches[0] if matches else None


def clang_on_path() -> tuple[str | None, str]:
    """Version and bin directory of the clang on PATH.

    Returns (None, "") when clang is unavailable.
    """
    exe = shutil.which("clang")
    if not exe:
        return None, ""
    try:
        out = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""
    m = re.search(r"clang version (\d+)\.(\d+)\.(\d+)", out)
    if not m:
        return None, ""
    return f"{m.group(1)}.{m.group(2)}.{m.group(3)}", str(Path(exe).parent)


def collect() -> dict[str, str]:
    env: dict[str, str] = {}

    toolbox = find_tool_dir("cmsis-toolbox")
    if toolbox:
        env["CMSIS_TOOLBOX_ROOT"] = str(toolbox)
        env["CMSIS_COMPILER_ROOT"] = str(toolbox / "etc")
        env["PATH"] = str(toolbox / "bin")

    atfe = find_tool_dir("atfe")
    if atfe:
        env["ATFE_ROOT"] = str(atfe)
        env["ATFE_CONFIG_DIR"] = str(atfe)
        env["CLANG_TOOLCHAIN_20_1_0"] = str(atfe / "bin")
        env["PATH"] = os.pathsep.join(filter(None, [
            env.get("PATH"), str(atfe / "bin"),
        ]))
    else:
        # ATfE not downloaded yet: fall back to a clang on PATH so that
        # cbuild can still resolve a CLANG toolchain.
        version, clang_dir = clang_on_path()
        if version:
            major, minor, patch = version.split(".")
            env["CLANG_TOOLCHAIN_%s_%s_%s" % (major, minor, patch)] = clang_dir

    renode = find_tool_dir("renode")
    if renode:
        # The portable package keeps Renode.exe in bin/ (the MSI install puts
        # it in the package root), so probe both layouts.
        renode_bin = renode / "bin" if (renode / "bin").is_dir() else renode
        env["PATH"] = os.pathsep.join(filter(None, [env.get("PATH"), str(renode_bin)]))

    env["CMSIS_PACK_ROOT"] = str(ROOT / ".packs")
    return env


def main() -> int:
    env = collect()
    shell = "--shell" in sys.argv
    for key, value in env.items():
        if key == "PATH":
            continue
        if shell:
            print(f'export {key}="{value}"')
        else:
            print(f"{key}={value}")
    if shell:
        print(f'export PATH="{env.get("PATH", "")}"')
    else:
        print(f"PATH={env.get('PATH', '')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
