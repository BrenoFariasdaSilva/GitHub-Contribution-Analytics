"""Install the official GitHub CLI release locally with checksum verification."""

# Security boundary: Run only the official checksum-verified executable at its absolute temporary path.

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import re
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_ARCHIVE = 128 * 1024 * 1024


def release_asset(system: str, machine: str, version: str) -> str:
    """Map supported platform architectures to official GitHub CLI release names."""
    arch = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "i386": "386",
        "i686": "386",
        "x86": "386",
        "armv6l": "armv6",
        "armv7l": "armv6",
    }.get(machine.lower())
    targets = {
        "Linux": ("linux", "tar.gz", {"amd64", "arm64", "386", "armv6"}),
        "Darwin": ("macOS", "zip", {"amd64", "arm64"}),
        "Windows": ("windows", "zip", {"amd64", "arm64", "386"}),
    }
    target = targets.get(system)
    if not target or arch not in target[2]:
        raise RuntimeError(f"No managed GitHub CLI release for {system}/{machine}; see https://cli.github.com/")
    return f"gh_{version}_{target[0]}_{arch}.{target[1]}"


def require_https(url: str) -> None:
    """Reject non-HTTPS destinations and embedded credentials before opening a URL."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise RuntimeError("GitHub CLI downloads require HTTPS without embedded credentials")


class HTTPSRedirectHandler(HTTPRedirectHandler):
    """Reject insecure redirects before urllib sends a follow-up request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Validate the redirect destination, then delegate normal redirect handling."""
        require_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_bytes(url: str, limit: int) -> bytes:
    """Download over HTTPS with a bounded response size and no account credentials."""
    require_https(url)
    request = Request(url, headers={"User-Agent": "GitHub-Contribution-Analytics/setup"})  # noqa: S310
    opener = build_opener(HTTPSRedirectHandler())
    with opener.open(request, timeout=60) as response:
        require_https(response.geturl())
        content = response.read(limit + 1)
    if len(content) > limit:
        raise RuntimeError("GitHub CLI download exceeded its size limit")
    return content


def verified_binary(archive: bytes, manifest: bytes, asset: str, binary: str) -> bytes:
    """Verify the official checksum and read only the regular executable, never extract paths."""
    hashes = {}
    for line in manifest.decode("utf-8").splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", fields[0]):
            hashes[fields[1].lstrip("*")] = fields[0].lower()
    if hashlib.sha256(archive).hexdigest() != hashes.get(asset):
        raise RuntimeError("GitHub CLI release checksum mismatch or missing checksum")
    if asset.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            matches = [
                info for info in package.infolist() if not info.is_dir() and PurePosixPath(info.filename).name == binary
            ]
            if len(matches) != 1 or matches[0].file_size > MAX_ARCHIVE:
                raise RuntimeError("Unexpected GitHub CLI ZIP contents")
            return package.read(matches[0])
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as package:
        matches = [info for info in package.getmembers() if info.isfile() and PurePosixPath(info.name).name == binary]
        if len(matches) != 1 or matches[0].size > MAX_ARCHIVE:
            raise RuntimeError("Unexpected GitHub CLI tar archive contents")
        stream = package.extractfile(matches[0])
        if stream is None:
            raise RuntimeError("GitHub CLI binary missing from release archive")
        return stream.read(MAX_ARCHIVE + 1)


def install_release(destination: Path) -> None:
    """Install a verified official executable atomically without administrator privileges."""
    try:
        release = json.loads(fetch_bytes("https://api.github.com/repos/cli/cli/releases/latest", 4 * 1024 * 1024))
        tag = release["tag_name"]
        if not isinstance(tag, str) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            raise RuntimeError("Unexpected GitHub CLI release tag")
        version = tag[1:]
        asset = release_asset(platform.system(), platform.machine(), version)
        manifest_name = f"gh_{version}_checksums.txt"
        base = f"https://github.com/cli/cli/releases/download/{tag}/"
        manifest = fetch_bytes(base + manifest_name, 1024 * 1024)
        archive = fetch_bytes(base + asset, MAX_ARCHIVE)
        executable = verified_binary(archive, manifest, asset, destination.name)
        if not executable or len(executable) > MAX_ARCHIVE:
            raise RuntimeError("Invalid GitHub CLI executable size")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
            candidate = Path(directory) / destination.name
            candidate.write_bytes(executable)
            candidate.chmod(0o755)
            result = subprocess.run([str(candidate), "--version"], capture_output=True, check=False, timeout=15)  # noqa: S603
            if result.returncode:
                raise RuntimeError("Downloaded GitHub CLI executable failed its version check")
            os.replace(candidate, destination)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        tarfile.TarError,
        zipfile.BadZipFile,
        subprocess.TimeoutExpired,
    ) as error:
        raise RuntimeError("Official GitHub CLI download failed; see https://cli.github.com/") from error
