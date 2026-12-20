#!/usr/bin/env python3
"""Download the Arm Toolchain for Embedded (ATfE) archive.

The GitHub release asset is ~800 MiB and the corporate proxy in front of this
machine drops long-lived urllib connections mid-transfer. This script uses
HTTP Range requests with a generous per-attempt timeout and keeps whatever
bytes arrived, so the transfer resumes instead of restarting.

Usage:
    python scripts/download_atfe.py <version> <dest.zip>
"""

from __future__ import annotations

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

ASSET_TEMPLATE = "ATfE-{version}-Windows-x86_64.zip"
BASE_URL = "https://github.com/arm/arm-toolchain/releases/download/release-{version}-ATfE"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    version, dest_str = sys.argv[1], sys.argv[2]
    dest = Path(dest_str)
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"{BASE_URL.format(version=version)}/{ASSET_TEMPLATE.format(version=version)}"

    total = 0
    for attempt in range(1, 11):
        have = dest.stat().st_size if dest.exists() else 0
        headers = {"User-Agent": "modern-embed/0.1"}
        if have:
            headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                total = int(resp.headers.get("Content-Length", 0))
                append = have > 0 and resp.status == 206
                mode = "ab" if append else "wb"
                if append:
                    print(f"[atfe] resuming at {have / 1e6:.1f} MB", flush=True)
                elif have:
                    print("[atfe] server ignored Range, restarting", flush=True)
                with dest.open(mode) as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        have += len(chunk)
                        if total and have % (32 * 1024 * 1024) < len(chunk):
                            print(f"[atfe] {have / 1e6:.1f} / {total / 1e6:.1f} MB", flush=True)
            size = dest.stat().st_size
            print(f"[atfe] downloaded {size / 1e6:.1f} MB", flush=True)
            if total and size < total:
                print(f"[atfe] short read {size} != {total}", flush=True)
                time.sleep(3)
                continue
            print(f"[atfe] sha256 {sha256(dest)}", flush=True)
            return 0
        except Exception as exc:  # noqa: BLE001 - retry on any transport error
            print(f"[atfe] attempt {attempt} failed: {exc}", flush=True)
            time.sleep(min(5 * attempt, 30))
    raise SystemExit("[atfe] download failed")


if __name__ == "__main__":
    raise SystemExit(main())
