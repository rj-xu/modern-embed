#!/usr/bin/env python3
"""Run clang-format (and optionally clang-tidy) over the project sources.

Usage:
    python scripts/lint.py format          # rewrite files in place
    python scripts/lint.py format-check    # report diffs, non-zero exit if unformatted
    python scripts/lint.py tidy            # run clang-tidy with a compile database

The source set is derived from the stage directories so it stays in sync with
the CMSIS build. Files under qemu/ and renode/ are excluded: they are model
implementations in other languages with their own style conventions.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A clang diagnostic line: "<path>:<line>:<col>: warning: ..." / "error: ...".
DIAG_RE = re.compile(r"^\S+:\d+:\d+:\s+(warning|error):")

# Stage source directories that belong to the firmware build.
SOURCE_DIRS = ["common/src", "bootrom/src", "bootloader/src", "firmware/src"]
HEADER_DIRS = ["common/include"]

# Directories never touched by the firmware linter.
EXCLUDED = {"qemu", "renode", ".tools", ".pixi", ".packs", "out", "tmp"}

INCLUDE_DIRS = [
    str(ROOT / "common" / "include"),
    str(ROOT / ".tools" / "atfe-20.1.0" / "bin"),
]

# Mirror the flags CMSIS-Toolbox generates for device ARMCM7
# (Dfpu="DP_FPU" -> armv7em-none-eabihf / fpv5-d16 / hard float).
# See etc/CLANG.*.cmake in the CMSIS-Toolbox distribution.
TARGET_FLAGS = [
    "--target=armv7em-none-eabihf",
    "-mcpu=cortex-m7",
    "-mfpu=fpv5-d16",
    "-mfloat-abi=hard",
    "-std=c23",
    "-ffreestanding",
]


def cmsis_include_dirs() -> list[str]:
    """Locate the CMSIS Core and Cortex-DFP device include directories.

    - CMSIS Core  (CMSIS/Core/Include) provides core_cm7.h.
    - Cortex_DFP  (Device/ARMCM7/Include) provides the generic ARMCM7 device
      header, which defines IRQn_Type / __FPU_PRESENT / __NVIC_PRIO_BITS that
      core_cm7.h depends on.  CMSIS 6 moved the generic pseudo-devices out of
      ARM::CMSIS into ARM::Cortex_DFP.

    Both ship inside CMSIS packs unpacked under <pack-root>/<vendor>/<pack>/.
    Search the local pack root first, then the user-level default install.
    """
    roots = [ROOT / ".packs", Path.home() / "AppData/Local/Arm/Packs"]
    found: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        for pattern in ("**/CMSIS/Core/Include/core_cm7.h", "**/Device/ARMCM7/Include/ARMCM7.h"):
            for header in sorted(root.glob(pattern), reverse=True):
                d = str(header.parent)
                if d not in found:
                    found.append(d)
    return found


def all_include_dirs() -> list[str]:
    dirs = list(INCLUDE_DIRS)
    for d in cmsis_include_dirs():
        if d not in dirs:
            dirs.append(d)
    return dirs


def find_tool(name: str) -> str:
    """Locate clang-format / clang-tidy: PATH first, then the ATfE install."""
    found = shutil.which(name)
    if found:
        return found
    atfe = ROOT / ".tools" / "atfe-20.1.0" / "bin"
    for ext in ("", ".exe"):
        candidate = atfe / f"{name}{ext}"
        if candidate.exists():
            return str(candidate)
    raise SystemExit(f"[lint] {name} not found in PATH or {atfe}")


def collect_files() -> list[Path]:
    files: list[Path] = []
    for d in SOURCE_DIRS + HEADER_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for pattern in ("*.c", "*.h"):
            files.extend(sorted(base.rglob(pattern)))
    return [f for f in files if not any(part in EXCLUDED for part in f.parts)]


def cmd_format(mode: str) -> int:
    tool = find_tool("clang-format")
    files = collect_files()
    if not files:
        raise SystemExit("[lint] no sources found")
    print(f"[lint] clang-format ({mode}) on {len(files)} files")
    rc = 0
    for f in files:
        if mode == "format":
            subprocess.run([tool, "-i", "--style=file", str(f)], check=True)
        else:
            result = subprocess.run(
                [tool, "--style=file", "--dry-run", "--Werror", str(f)],
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                print(f"[lint] UNFORMATTED: {f.relative_to(ROOT)}")
                print(result.stderr.strip()[:2000])
                rc = 1
    if mode == "format":
        print("[lint] formatting done")
    elif rc == 0:
        print("[lint] all files formatted")
    return rc


def find_compile_db() -> list[Path]:
    """Locate every compile_commands.json produced by `pixi run database`."""
    candidates = sorted(ROOT.glob("out/**/compile_commands.json"))
    candidates += [ROOT / "compile_commands.json"]
    return [c for c in candidates if c.is_file()]


def split_command(cmd: str) -> list[str]:
    """Split a JSON-database `command` string into argv elements.

    CMake writes Windows paths with backslashes and only quotes them when the
    path contains spaces, so a POSIX shell split would eat the backslashes.
    ``shlex`` with ``posix=False`` keeps them; surrounding quotes are removed.
    """
    try:
        tokens = shlex.split(cmd, posix=False)
    except ValueError:
        tokens = cmd.split()
    out = []
    for t in tokens:
        if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
            t = t[1:-1]
        out.append(t)
    return out


def _norm(path: str | Path) -> str:
    """Normalise a path for dictionary keys (case-insensitive on Windows)."""
    return os.path.normcase(os.path.normpath(str(path)))


def collect_compile_db_entries() -> dict[str, dict]:
    """Merge all discovered compilation databases into argv form.

    ``cbuild`` emits ``{"command": "<string>"}`` entries.  clang-tidy accepts
    those, but only for files it can match by path; anything else falls back
    to a synthesised command line that mis-parses Windows absolute paths.
    Converting to an explicit ``arguments`` array and merging every context
    makes the database deterministic and complete.
    """
    entries: dict[str, dict] = {}
    for db_path in find_compile_db():
        try:
            data = json.loads(db_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[lint] skipping unreadable database {db_path}: {exc}")
            continue
        for item in data:
            args = item.get("arguments")
            if not args:
                cmd = item.get("command")
                if not cmd:
                    continue
                args = split_command(cmd)
            directory = item.get("directory") or str(ROOT)
            if not Path(directory).is_dir():
                directory = str(ROOT)
            src = item.get("file")
            if not src:
                continue
            entries.setdefault(_norm(src), {
                "directory": directory,
                "file": src,
                "arguments": args,
            })
    return entries


def write_fallback_entry(f: Path) -> dict:
    """Build a compilation entry for a file the real database does not cover."""
    return {
        "directory": str(ROOT),
        "file": str(f),
        "arguments": list(TARGET_FLAGS) + [f"-I{d}" for d in all_include_dirs()] + [str(f)],
    }


def tidy_db_option(tool: str, db_dir: Path) -> list[str]:
    """Return the args this clang-tidy uses to point at a compilation database.

    Upstream LLVM exposes `--compile-commands-dir=<dir>`; some vendor builds
    only expose the older `-p <dir>` (two separate argv elements). Probe
    --help and pick what is available.
    """
    try:
        help_out = subprocess.run([tool, "--help"], capture_output=True, text=True).stdout
    except OSError:
        help_out = ""
    if "--compile-commands-dir" in help_out:
        return [f"--compile-commands-dir={db_dir}"]
    return ["-p", str(db_dir)]


def cmd_tidy() -> int:
    tool = find_tool("clang-tidy")
    files = collect_files()

    # Merge every real compilation database, then top up the files that no
    # context covers so that clang-tidy never has to synthesise a command
    # line of its own (it mis-parses Windows absolute paths).
    entries = collect_compile_db_entries()
    real = len(entries)
    for f in files:
        if _norm(f) not in entries:
            entries[_norm(f)] = write_fallback_entry(f)
    fallback = len(entries) - real

    db_dir = ROOT / ".clang-tidy-db"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = db_dir / "compile_commands.json"
    db_path.write_text(json.dumps(list(entries.values()), indent=2) + "\n", encoding="utf-8")
    if real:
        print(f"[lint] compilation database: {real} entries from out/**, "
              f"{fallback} fallback entries -> {db_path}")
    else:
        print(f"[lint] no compile_commands.json found; using {fallback} fallback entries")
        print("[lint] (run 'pixi run database' for the full CMSIS-aware database)")

    cmd = [tool]
    cmd += tidy_db_option(tool, db_dir)
    # The target triple must also be supplied via --extra-arg-before: some
    # clang-tidy builds ignore --target coming from the compilation database
    # and then reject -mcpu for the host target.
    for flag in TARGET_FLAGS:
        cmd.append(f"--extra-arg-before={flag}")
    # The header filter must accept both '/' and '\': clang prints Windows
    # header paths with backslashes, and a POSIX-only pattern would silently
    # drop every diagnostic located in common/include.
    cmd += ["--header-filter=.*[/\\\\](common|bootrom|bootloader|firmware)[/\\\\].*"]
    cmd += [str(f) for f in files]

    print(f"[lint] clang-tidy on {len(files)} files")
    result = subprocess.run(cmd, capture_output=True, text=True)
    out = result.stdout + result.stderr
    if out.strip():
        print(out)

    # clang-tidy's exit code only counts diagnostics located in the main file.
    # Diagnostics in our own headers are printed but do not change the exit
    # code, so relying on the return value alone lets the gate pass silently.
    # Count what was actually reported instead.
    findings = [ln for ln in out.splitlines() if DIAG_RE.match(ln)]
    if findings:
        print(f"[lint] clang-tidy reported {len(findings)} finding(s) (see above)")
        return 1
    if result.returncode not in (0, 1):
        print(f"[lint] clang-tidy failed with exit code {result.returncode}")
        return result.returncode
    if result.returncode == 1:
        print("[lint] clang-tidy reported findings (see above)")
        return 1
    print("[lint] clang-tidy clean")
    return 0


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("format", "format-check", "tidy"):
        raise SystemExit(__doc__)
    action = sys.argv[1]
    if action == "tidy":
        return cmd_tidy()
    return cmd_format(action)


if __name__ == "__main__":
    raise SystemExit(main())
