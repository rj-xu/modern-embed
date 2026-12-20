#!/usr/bin/env python3
"""Build all 4 targets x 3 build modes x 3 stages via cbuild.

Usage: pixi run build-all
"""

from __future__ import annotations

import os
import subprocess
import sys

TARGETS = ["Board", "HAPS", "Renode", "QEMU"]
BUILDS = ["Debug", "Release", "Performance"]
PROJECTS = ["BootROM", "Bootloader", "Firmware"]


def main() -> int:
    solution = os.environ.get("SOLUTION", "solution/hbf.csolution.yml")
    contexts = []
    for project in PROJECTS:
        for build in BUILDS:
            for target in TARGETS:
                contexts.append(f"{project}.{build}+{target}")

    # All contexts go into a single cbuild call on purpose: cbuild numbers the
    # intermediate directories by the position of the context in the selected
    # list, so splitting the build into several calls makes the numbering
    # shift and the stale CMake caches collide.  -r wipes the intermediate
    # directories first, which keeps repeated runs reproducible.
    cmd = ["cbuild", solution, "--packs", "-r"]
    for ctx in contexts:
        cmd += ["-c", ctx]
    print(f"[build-all] {len(contexts)} contexts: {' '.join(contexts)}", flush=True)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        print("[build-all] FAILED", file=sys.stderr)
        return proc.returncode
    print(f"[build-all] all {len(contexts)} contexts built successfully")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
