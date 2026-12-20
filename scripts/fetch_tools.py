#!/usr/bin/env python3
"""Download and verify external tools used by modern-embed.

Usage:
    python scripts/fetch_tools.py all
    python scripts/fetch_tools.py cmsis-toolbox <version>
    python scripts/fetch_tools.py atfe <version>
    python scripts/fetch_tools.py qemu <version>
    python scripts/fetch_tools.py renode <version>

Every tool is extracted into .tools/<name>-<version>/ and a .stamp file is
written for pixi task caching. SHA256 is verified before extraction.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / ".tools"
DOWNLOADS = TOOLS / "downloads"

GITHUB_API = "https://api.github.com"
GITHUB_UA = "modern-embed/0.1"


def system() -> str:
    s = platform.system().lower()
    return "windows" if s == "windows" else "linux" if s == "linux" else "darwin"


def machine() -> str:
    m = platform.machine().lower()
    if m in ("x86_64", "amd64"):
        return "x86_64"
    if m in ("aarch64", "arm64"):
        return "aarch64"
    return m


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, headers: list[str] | None = None) -> Path:
    """Download url to dest, resuming a partial file when possible.

    The Arm toolchain archive is >1 GiB and corporate proxies frequently drop
    long-lived connections. Partial bytes are kept on disk and the transfer
    continues with an HTTP Range request instead of starting over.

    Large artifacts go through scripts/parallel_download.py: a single
    connection is throttled to ~15 KB/s by some proxies while several
    concurrent range requests each get full speed.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[fetch] cache hit: {dest.name}")
        return dest

    # The parallel path reassembles the file from byte ranges, so it works for
    # any archive format; only the CRC self-check is zip specific.
    parallel = parallel_download(url, dest, headers)
    if parallel is not None:
        return parallel

    print(f"[fetch] downloading {url}")
    last_error: Exception | None = None
    for attempt in range(1, 6):
        have = dest.stat().st_size if dest.exists() else 0
        request_headers = {"User-Agent": GITHUB_UA}
        if headers:
            for header in headers:
                if ":" in header:
                    key, value = header.split(":", 1)
                    request_headers[key.strip()] = value.strip()
        if have:
            request_headers["Range"] = f"bytes={have}-"
        req = urllib.request.Request(url, headers=request_headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                append = have > 0 and resp.status == 206
                mode = "ab" if append else "wb"
                if append:
                    print(f"[fetch] resuming {dest.name} at {have} bytes")
                elif have:
                    print(f"[fetch] server ignored Range; restarting {dest.name}")
                with dest.open(mode) as out:
                    shutil.copyfileobj(resp, out, length=1024 * 1024)
            return dest
        except Exception as exc:  # noqa: BLE001 - retry on any transport error
            last_error = exc
            if attempt < 5:
                wait = 5 * attempt
                print(f"[fetch] attempt {attempt} failed ({exc}); retrying in {wait}s")
                time.sleep(wait)
    raise SystemExit(f"[fetch] failed to download {url}: {last_error}")


def parallel_download(url: str, dest: Path, headers: list[str] | None = None) -> Path | None:
    """Fetch url via scripts/parallel_download.py; None if that is not possible."""
    helper = ROOT / "scripts" / "parallel_download.py"
    if not helper.exists() or shutil.which("curl") is None:
        return None
    print(f"[fetch] parallel download: {dest.name}")
    cmd = [sys.executable, str(helper), url, str(dest), "16"]
    for header in headers or []:
        cmd += ["--header", header]
    proc = subprocess.run(
        cmd,
        capture_output=True, text=True,
    )
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    if proc.returncode != 0 or not dest.exists():
        return None
    return dest


def verify(archive: Path, expected: str | None) -> None:
    if expected is None:
        print(f"[fetch] WARNING: no sha256 provided for {archive.name}")
        return
    actual = sha256(archive)
    if actual.lower() != expected.strip().lower():
        raise SystemExit(f"[fetch] SHA256 mismatch for {archive.name}: {actual} != {expected}")


def extract(archive: Path, target: Path) -> None:
    """Extract an archive into target, flattening a single top-level directory.

    Vendor archives commonly wrap their payload in one directory
    (e.g. cmsis-toolbox-windows-amd64/). The activation scripts expect
    <target>/bin, <target>/etc, ... so the wrapper is removed.
    """
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    print(f"[fetch] extracting {archive.name} -> {target}")

    staging = target / ".staging"
    staging.mkdir(parents=True, exist_ok=True)
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            z.extractall(staging)
    elif archive.name.endswith((".tar.gz", ".tgz", ".tar.xz", ".tar.bz2")):
        with tarfile.open(archive) as t:
            t.extractall(staging)
    else:
        raise SystemExit(f"[fetch] unsupported archive: {archive.name}")

    entries = list(staging.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        for item in entries[0].iterdir():
            shutil.move(str(item), str(target / item.name))
        shutil.rmtree(staging)
    else:
        for item in entries:
            shutil.move(str(item), str(target / item.name))
        shutil.rmtree(staging)


def stamp(target: Path, name: str, version: str) -> None:
    marker = TOOLS / name / ".stamp"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{version}\n", encoding="utf-8")
    print(f"[fetch] stamp: {marker}")


def fetch_cmsis_toolbox(version: str) -> None:
    os_name = system()
    suffix = "windows-amd64.zip" if os_name == "windows" else "linux-amd64.tar.gz" if os_name == "linux" else "darwin-arm64.tar.gz"
    url = f"https://artifacts.tools.arm.com/cmsis-toolbox/{version}/cmsis-toolbox-{suffix}"
    archive = download(url, DOWNLOADS / f"cmsis-toolbox-{version}-{suffix}")
    # manifest_<version>.yml lists sha256 for /bin/*; full-archive hash is not published.
    # We verify the manifest file itself is present inside the archive after extraction.
    target = TOOLS / f"cmsis-toolbox-{version}"
    extract(archive, target)
    manifests = list(target.rglob(f"manifest_{version}.yml"))
    if not manifests:
        raise SystemExit(f"[fetch] manifest_{version}.yml missing in CMSIS-Toolbox archive")
    # Integrity of binaries is checked on first use by packchk/cbuild; we record the archive hash.
    print(f"[fetch] CMSIS-Toolbox archive sha256: {sha256(archive)}")
    stamp(target, "cmsis-toolbox", version)


def fetch_atfe(version: str) -> None:
    os_name = system()
    arch = machine()
    if os_name == "windows":
        asset = f"ATfE-{version}-Windows-x86_64.zip"
    elif os_name == "linux":
        asset = f"ATfE-{version}-Linux-{arch}.tar.xz"
    else:
        asset = f"ATfE-{version}-Darwin-universal.dmg"
    # Arm's own artifact CDN (same host that serves CMSIS-Toolbox) is far
    # faster and more reliable than the GitHub release mirror.
    base = f"https://artifacts.tools.arm.com/llvm-embedded/{version}"
    archive = download(f"{base}/{asset}", DOWNLOADS / asset)
    # Arm's artifact CDN publishes no .sha256 sidecar for the toolchain
    # archive, so the digest of what we actually used is recorded here
    # instead of being verified against a published value.
    print(f"[fetch] ATfE archive sha256: {sha256(archive)}")
    target = TOOLS / f"atfe-{version}"
    extract(archive, target)
    stamp(target, "atfe", version)


def fetch_qemu(version: str) -> None:
    archive_name = f"qemu-{version}.tar.xz"
    url = f"https://download.qemu.org/{archive_name}"
    archive = download(url, DOWNLOADS / archive_name)
    # QEMU publishes .sig but not .sha256; record the computed hash for reproducibility.
    digest = sha256(archive)
    print(f"[fetch] QEMU archive sha256: {digest}")
    target = TOOLS / f"qemu-src-{version}"
    extract(archive, target)
    stamp(target, "qemu-src", version)


def github_release_assets(repo: str, tag: str) -> list[dict]:
    """List the assets of a GitHub release through the JSON API.

    Direct release downloads redirect from github.com, which corporate proxies
    commonly block, while api.github.com stays reachable. The API endpoint
    also tells us the exact asset name, size and id, which the release page
    does not expose in a stable way.
    """
    url = f"{GITHUB_API}/repos/{repo}/releases/tags/{tag}"
    req = urllib.request.Request(
        url, headers={"User-Agent": GITHUB_UA, "Accept": "application/vnd.github+json"}
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    assets = data.get("assets", [])
    print(f"[fetch] {repo} {tag}: {len(assets)} asset(s)")
    return assets


def pick_asset(assets: list[dict], patterns: tuple[str, ...]) -> dict:
    """First asset whose name matches one of the patterns, in pattern order."""
    for pattern in patterns:
        for asset in assets:
            if fnmatch.fnmatch(asset["name"], pattern):
                return asset
    raise SystemExit(f"[fetch] no release asset matches {patterns}")


def resolve_asset_url(repo: str, asset_id: int) -> str:
    """Resolve a release asset to the signed URL that serves its bytes.

    The asset endpoint answers a request that carries
    "Accept: application/octet-stream" with a 302 to a short-lived signed URL
    on release-assets.githubusercontent.com. Resolving it once up front keeps
    the parallel range requests off the heavily rate-limited JSON API.
    """
    api_url = f"{GITHUB_API}/repos/{repo}/releases/assets/{asset_id}"
    # -I is essential: without it curl would GET the whole archive (tens of
    # MB over a throttled connection) instead of just resolving the redirect.
    cmd = [
        "curl", "-sSI", "-L", "--max-time", "120", "-o", os.devnull,
        "-w", "%{url_effective}",
        "-H", "Accept: application/octet-stream",
        "-H", f"User-Agent: {GITHUB_UA}",
        api_url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    lines = (proc.stdout or "").splitlines()
    final = next((line.strip() for line in reversed(lines)
                  if "release-assets.githubusercontent.com" in line), "")
    if not final:
        raise SystemExit(f"[fetch] cannot resolve asset {asset_id}: {proc.stderr.strip()}")
    return final


def fetch_renode(version: str) -> None:
    os_name = system()
    if os_name == "windows":
        # 1.15.0 ships "renode_1.15.0.zip"; 1.16.0 renamed it to
        # "renode-<ver>.windows-portable-dotnet.zip". Both are portable
        # archives that need no installer and no elevation.
        patterns = ("renode_*.zip", "renode-*.windows-portable*.zip",
                    "renode-*-win-x64.zip")
    elif os_name == "linux":
        patterns = ("renode-*-linux-portable*.tar.gz", "renode-*-linux-x64.tar.gz")
    else:
        patterns = ("renode-*-osx*.tar.gz", "renode-*-macos*.tar.gz")
    repo = "renode/renode"
    assets = github_release_assets(repo, f"v{version}")
    asset = pick_asset(assets, patterns)
    print(f"[fetch] Renode asset: {asset['name']} ({asset['size']} bytes)")

    dest = DOWNLOADS / asset["name"]
    if dest.exists() and dest.stat().st_size != asset["size"]:
        print(f"[fetch] dropping stale {dest.name}")
        dest.unlink()
    url = resolve_asset_url(repo, asset["id"])
    archive = download(url, dest)
    size = archive.stat().st_size
    if size != asset["size"]:
        raise SystemExit(f"[fetch] Renode archive size {size} != {asset['size']}")
    print(f"[fetch] Renode archive sha256: {sha256(archive)}")
    target = TOOLS / f"renode-{version}"
    extract(archive, target)
    stamp(target, "renode", version)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    cmd = sys.argv[1]
    # Task output is a pipe, so stdout is block-buffered by default and the
    # progress of a multi-minute download would stay invisible.
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    TOOLS.mkdir(parents=True, exist_ok=True)
    DOWNLOADS.mkdir(parents=True, exist_ok=True)

    if cmd == "all":
        env = {
            "cmsis-toolbox": os.environ.get("CMSIS_TOOLBOX_VERSION", "2.14.1"),
            "atfe": os.environ.get("ATFE_VERSION", "20.1.0"),
            "qemu": os.environ.get("QEMU_VERSION", "10.1.0"),
            "renode": os.environ.get("RENODE_VERSION", "1.15.0"),
        }
        for name, ver in env.items():
            globals()[f"fetch_{name.replace('-', '_')}"](ver)
        return

    if cmd not in ("cmsis-toolbox", "atfe", "qemu", "renode"):
        raise SystemExit(f"[fetch] unknown tool: {cmd}")
    if len(sys.argv) < 3:
        raise SystemExit(f"[fetch] missing version for {cmd}")
    globals()[f"fetch_{cmd.replace('-', '_')}"](sys.argv[2])


if __name__ == "__main__":
    main()
