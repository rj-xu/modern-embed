#!/usr/bin/env python3
"""Run the Renode Robot test for the three-stage boot chain.

Renode's own `renode-test.bat` needs the Windows `py` launcher, which cannot
see the pixi environment. This wrapper calls Robot directly and supplies the
variables the Renode keyword library expects:

  RENODEKEYWORDS : path to <renode>/tests/renode-keywords.robot
  DIRECTORY      : directory that holds Renode.exe (the keyword library starts
                   the Robot remote server from there)
  PORT_NUMBER    : TCP port of that remote server

Usage:
    python scripts/run_renode_test.py [robot file]
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / ".tools"
DEFAULT_ROBOT = ROOT / "renode" / "tests" / "boot_chain.robot"


def find_renode() -> Path:
    """Locate the Renode installation directory."""
    version = os.environ.get("RENODE_VERSION", "1.15.0")
    candidates = [
        TOOLS / f"renode-{version}" / "bin",   # portable package layout
        TOOLS / f"renode-{version}",           # flat / MSI layout
    ]
    for candidate in candidates:
        if (candidate / "Renode.exe").exists() or (candidate / "renode.exe").exists():
            return candidate
    raise SystemExit(
        f"[renode-test] no Renode installation under {TOOLS}\n"
        f"[renode-test] run 'pixi run bootstrap' first"
    )


def main() -> int:
    renode_dir = find_renode()
    keywords = renode_dir.parent / "tests" / "renode-keywords.robot"
    if not keywords.exists():
        raise SystemExit(f"[renode-test] missing keyword library: {keywords}")

    robot_file = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ROBOT
    if not robot_file.exists():
        raise SystemExit(f"[renode-test] missing test file: {robot_file}")

    port = os.environ.get("RENODE_ROBOT_PORT", "9999")
    output_dir = ROOT / "tmp" / "robot"
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "robot",
        "--variable", f"RENODEKEYWORDS:{keywords}",
        "--variable", f"DIRECTORY:{renode_dir}",
        "--variable", f"PORT_NUMBER:{port}",
        # Renode's own run_tests.py injects RESULTS_DIRECTORY; the keyword
        # library uses it for snapshots and profiler output.
        "--variable", f"RESULTS_DIRECTORY:{output_dir}",
        "--outputdir", str(output_dir),
        str(robot_file),
    ]
    print(f"[renode-test] keywords : {keywords}")
    print(f"[renode-test] binary dir: {renode_dir}")
    print(f"[renode-test] port     : {port}")
    print(f"[renode-test] test     : {robot_file}")
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0:
        print(f"[renode-test] FAILED (robot exit {proc.returncode}); "
              f"report in {output_dir}")
    else:
        print("[renode-test] PASSED")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
