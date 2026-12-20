#!/usr/bin/env python3
"""Parallel range-chunk downloader for large artifacts.

The corporate proxy in front of this machine throttles a single connection to
roughly 15 KB/s, but serves several connections at full speed each.  This
script therefore splits the artifact into byte ranges and transfers them
concurrently, then concatenates the pieces.

Layout on disk (all next to the destination):

    <dest>.part<start>   one file per grid chunk; the grid is the unit that
                         survives a restart, so complete chunks are reused
    <dest>.seg<start>    one file per sub-range; the unit that a single
                         connection actually fetches

A grid chunk is split into several sub-ranges so that many connections stay
busy even when only a few chunks are still missing.

Usage:
    python scripts/parallel_download.py <url> <dest> [chunks] [workers]
                                         [--header "Key: value"] ...
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CHUNK_DEFAULT = 16
WORKERS_DEFAULT = 32

# Abort a transfer that stalls below SPEED_LIMIT for SPEED_TIME seconds.
SPEED_LIMIT = 16384
SPEED_TIME = 20
# Hard cap for a single connection.
MAX_TIME = 600
RETRIES = 12


def head_length(url: str, headers: list[str]) -> int:
    """Content length via a HEAD request, following redirects."""
    cmd = ["curl", "-sSIL", "--max-time", "60"]
    for header in headers:
        cmd += ["-H", header]
    cmd.append(url)
    proc = subprocess.run(
        cmd,
        capture_output=True, text=True,
    )
    length = None
    for line in proc.stdout.splitlines():
        if line.lower().startswith("content-length:"):
            length = int(line.split(":", 1)[1].strip())
    if length is None:
        raise SystemExit(f"[pdl] cannot determine size of {url}")
    return length


def split_range(start: int, end: int, parts: int) -> list[tuple[int, int]]:
    """Split the inclusive range [start, end] into at most `parts` pieces."""
    size = end - start + 1
    parts = max(1, min(parts, size))
    step = size // parts
    out = []
    cursor = start
    for i in range(parts):
        piece_end = end if i == parts - 1 else cursor + step - 1
        out.append((cursor, piece_end))
        cursor = piece_end + 1
    return out


def fetch_range(url: str, start: int, end: int, dest: Path, headers: list[str]) -> Path:
    """Download bytes [start, end] into dest, resuming a partial file.

    The resume offset is sent as an explicit HTTP Range request and the
    response body is appended to the segment file.  A 200 response (server
    ignored the Range header) is rejected, otherwise the segment would hold
    bytes from the wrong offset.
    """
    expected = end - start + 1
    tmp = dest.with_name(dest.name + ".tmp")
    for attempt in range(1, RETRIES + 1):
        have = dest.stat().st_size if dest.exists() else 0
        if have == expected:
            return dest
        if have > expected:
            dest.unlink(missing_ok=True)
            have = 0
        cmd = [
            "curl", "-sS", "-L",
            "--max-time", str(MAX_TIME),
            "--speed-limit", str(SPEED_LIMIT),
            "--speed-time", str(SPEED_TIME),
        ]
        for header in headers:
            cmd += ["-H", header]
        cmd += [
            "-r", f"{start + have}-{end}",
            "-o", str(tmp),
            "-w", "%{http_code}",
            url,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        code = (proc.stdout or "").strip()[-3:]
        size = tmp.stat().st_size if tmp.exists() else 0
        if code == "206" and size > 0:
            with dest.open("ab") as out, tmp.open("rb") as f:
                shutil.copyfileobj(f, out, length=1024 * 1024)
            tmp.unlink(missing_ok=True)
            have += size
            if have >= expected:
                return dest
        else:
            tmp.unlink(missing_ok=True)
            if code and code != "206":
                print(f"[pdl] range {start}-{end}: HTTP {code} (range refused)",
                      flush=True)
        print(f"[pdl] range {start}-{end} attempt {attempt}: {have}/{expected}",
              flush=True)
        time.sleep(min(3 * attempt, 20))
    raise SystemExit(f"[pdl] range {start}-{end} failed after {RETRIES} attempts")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_zip(path: Path) -> None:
    """CRC-check every entry so a mis-assembled archive cannot slip through."""
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
    except zipfile.BadZipFile as exc:
        raise SystemExit(f"[pdl] archive is not a valid zip: {exc}") from exc
    if bad is not None:
        raise SystemExit(f"[pdl] CRC mismatch in archive member: {bad}")
    print("[pdl] archive CRC verified", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Parallel range-chunk downloader")
    parser.add_argument("url")
    parser.add_argument("dest")
    parser.add_argument("chunks", nargs="?", type=int, default=CHUNK_DEFAULT)
    parser.add_argument("workers", nargs="?", type=int, default=WORKERS_DEFAULT)
    parser.add_argument("--header", action="append", default=[],
                        help="extra HTTP request header, repeatable")
    args = parser.parse_args()

    url = args.url
    dest = Path(args.dest)
    chunks = args.chunks
    workers = args.workers
    headers = args.header
    dest.parent.mkdir(parents=True, exist_ok=True)

    total = head_length(url, headers)
    print(f"[pdl] {total / 1e6:.1f} MB, grid {chunks}, workers {workers}", flush=True)

    step = total // chunks
    grid: list[tuple[int, int, Path]] = []
    for i in range(chunks):
        start = i * step
        end = (total - 1) if i == chunks - 1 else (start + step - 1)
        grid.append((start, end, dest.parent / f"{dest.name}.part{start}"))

    # Reuse chunks that are already complete; drop the rest.  A partial chunk
    # may have been produced by a faulty resume and cannot be trusted.
    todo: list[tuple[int, int]] = []
    for start, end, part in grid:
        expected = end - start + 1
        have = part.stat().st_size if part.exists() else 0
        if have == expected:
            continue
        if have:
            print(f"[pdl] discarding partial chunk {start} ({have}/{expected})",
                  flush=True)
            part.unlink(missing_ok=True)
        todo.append((start, end))

    if len(todo) < chunks:
        print(f"[pdl] reusing {chunks - len(todo)} complete chunk(s)", flush=True)

    # Spread the missing bytes over as many connections as requested.
    per_chunk = max(1, workers // len(todo)) if todo else 1
    plan: dict[int, list[tuple[int, int, Path]]] = {}
    for start, end in todo:
        plan[start] = [
            (s, e, dest.parent / f"{dest.name}.seg{s}")
            for s, e in split_range(start, end, per_chunk)
        ]
    segments = [seg for segs in plan.values() for seg in segs]

    start_time = time.time()
    if segments:
        missing = sum(e - s + 1 for s, e, _ in segments)
        print(f"[pdl] fetching {len(segments)} segment(s) "
              f"({missing / 1e6:.1f} MB)", flush=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(fetch_range, url, s, e, path, headers)
                       for s, e, path in segments]
            for f in futures:
                f.result()

    # Assemble chunk by chunk so a failure leaves the previous archive intact.
    tmp = dest.with_name(dest.name + ".merged")
    written = 0
    with tmp.open("wb") as out:
        for start, end, part in grid:
            expected = end - start + 1
            have = part.stat().st_size if part.exists() else 0
            if have == expected:
                with part.open("rb") as f:
                    shutil.copyfileobj(f, out, length=1024 * 1024)
                written += expected
                continue
            for s, e, seg in plan[start]:
                size = seg.stat().st_size if seg.exists() else 0
                if size != e - s + 1:
                    raise SystemExit(f"[pdl] segment {s}-{e} incomplete: {size}")
                with seg.open("rb") as f:
                    shutil.copyfileobj(f, out, length=1024 * 1024)
                written += size
    if written != total:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"[pdl] size mismatch {written} != {total}")

    os.replace(tmp, dest)
    for _, _, part in grid:
        part.unlink(missing_ok=True)
    for _, _, seg in segments:
        seg.unlink(missing_ok=True)

    elapsed = time.time() - start_time
    print(f"[pdl] done {total / 1e6:.1f} MB in {elapsed:.0f}s", flush=True)
    if dest.suffix == ".zip":
        verify_zip(dest)
    print(f"[pdl] sha256 {sha256(dest)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
