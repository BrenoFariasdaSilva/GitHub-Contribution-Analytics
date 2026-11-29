"""Exercise official asset selection, verification and local fallback without network."""

import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from contribution_analytics.gh_executable import gh_executable, local_gh
from scripts import gh_release, project_setup


@pytest.mark.parametrize(
    ("system", "machine", "suffix"),
    [
        ("Linux", "x86_64", "linux_amd64.tar.gz"),
        ("Linux", "aarch64", "linux_arm64.tar.gz"),
        ("Darwin", "arm64", "macOS_arm64.zip"),
        ("Darwin", "x86_64", "macOS_amd64.zip"),
        ("Windows", "AMD64", "windows_amd64.zip"),
        ("Windows", "ARM64", "windows_arm64.zip"),
    ],
)
def test_release_asset(system, machine, suffix):
    """Use official release naming for each major operating system and architecture."""
    assert gh_release.release_asset(system, machine, "2.100.0") == f"gh_2.100.0_{suffix}"


def test_zip_and_tar_checksum_verification():
    """Reject mismatched hashes and avoid arbitrary archive path extraction."""
    payload = b"gh executable test data"
    for asset, binary in [("gh.zip", "gh.exe"), ("gh.tar.gz", "gh")]:
        buffer = io.BytesIO()
        if asset.endswith(".zip"):
            with zipfile.ZipFile(buffer, "w") as package:
                package.writestr(f"gh-release/bin/{binary}", payload)
                package.writestr("../../outside", "ignored")
        else:
            with tarfile.open(fileobj=buffer, mode="w:gz") as package:
                entry = tarfile.TarInfo(f"gh-release/bin/{binary}")
                entry.size = len(payload)
                package.addfile(entry, io.BytesIO(payload))
        archive = buffer.getvalue()
        manifest = f"{hashlib.sha256(archive).hexdigest()}  {asset}\n".encode()
        assert gh_release.verified_binary(archive, manifest, asset, binary) == payload
        with pytest.raises(RuntimeError, match="checksum"):
            gh_release.verified_binary(archive, b"bad", asset, binary)


def test_fallback_and_managed_path(tmp_path: Path, monkeypatch):
    """The managed fallback works without a package manager and is selected by analysis."""

    def unavailable():
        """Simulate the absence of a supported package manager."""
        raise RuntimeError("no manager")

    monkeypatch.setattr(project_setup, "gh_available", lambda: False)
    monkeypatch.setattr(project_setup, "gh_installation_command", unavailable)
    invoked = []
    monkeypatch.setattr(project_setup, "install_managed_gh", lambda: invoked.append(True))
    monkeypatch.setenv("AUTO_INSTALL_GH", "1")
    project_setup.ensure_gh()
    assert invoked == [True]
    binary = local_gh(tmp_path)
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"test")
    assert gh_executable(tmp_path) == str(binary)


def test_release_install_is_atomic_and_checks_version(tmp_path, monkeypatch):
    """Mock official release responses and verify a failed candidate never replaces the existing binary."""
    import json
    from types import SimpleNamespace

    asset = "gh_2.100.0_macOS_arm64.zip"
    payload = b"new executable"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        package.writestr("release/bin/gh", payload)
    archive = buffer.getvalue()
    manifest = f"{hashlib.sha256(archive).hexdigest()}  {asset}\n".encode()
    replies = {
        "latest": json.dumps({"tag_name": "v2.100.0"}).encode(),
        "gh_2.100.0_checksums.txt": manifest,
        asset: archive,
    }
    monkeypatch.setattr(gh_release.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(gh_release.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(gh_release, "fetch_bytes", lambda url, _limit: replies[url.rsplit("/", 1)[-1]])
    destination = tmp_path / "gh"
    destination.write_bytes(b"old executable")
    monkeypatch.setattr(gh_release.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1))
    with pytest.raises(RuntimeError, match="version check"):
        gh_release.install_release(destination)
    assert destination.read_bytes() == b"old executable"
    monkeypatch.setattr(gh_release.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
    gh_release.install_release(destination)
    assert destination.read_bytes() == payload


@pytest.mark.parametrize(
    "url", ["http://github.com/a", "file:///tmp/a", "https://user:pass@github.com/a", "https://@github.com/a"]
)
def test_download_rejects_unsafe_destination(url, monkeypatch):
    """Reject unsafe input before constructing an opener or making a request."""
    monkeypatch.setattr(gh_release, "build_opener", lambda *_: pytest.fail("Unexpected network access"))
    with pytest.raises(RuntimeError, match="HTTPS"):
        gh_release.fetch_bytes(url, 1024)
    with pytest.raises(RuntimeError, match="HTTPS"):
        gh_release.HTTPSRedirectHandler().redirect_request(None, None, 302, "", {}, url)


def test_download_enforces_response_limit(monkeypatch):
    """Bound downloaded bytes even if an HTTPS server returns too much data."""
    from contextlib import nullcontext
    from types import SimpleNamespace

    response = SimpleNamespace(geturl=lambda: "https://github.com/a", read=lambda size: b"x" * size)
    opener = SimpleNamespace(open=lambda *a, **kw: nullcontext(response))
    monkeypatch.setattr(gh_release, "build_opener", lambda *_: opener)
    with pytest.raises(RuntimeError, match="size limit"):
        gh_release.fetch_bytes("https://github.com/a", 10)
