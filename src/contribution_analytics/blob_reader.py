"""Read committed Git blobs through one reusable, read-only subprocess."""

# Security boundary: Git is a trusted PATH dependency; commands use fixed options and validated object IDs.

from __future__ import annotations

import os
import re
import subprocess
from collections import OrderedDict
from pathlib import Path


class BlobReader:
    """Lazily open git cat-file --batch; use the same bytes as individual blob reads."""

    def __init__(self, repo: Path, *, max_bytes: int = 0):
        """Remember the repository without starting a process for an empty selection."""
        self.repo = repo
        self.max_bytes = max_bytes
        self.bytes_used = 0
        self.cached: OrderedDict[str, bytes] = OrderedDict()
        self.process: subprocess.Popen | None = None

    def __enter__(self) -> BlobReader:
        """Allow deterministic cleanup, including on collection errors."""
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        """Close pipes and reap the child process."""
        self.cached.clear()
        self.bytes_used = 0
        if self.process is not None:
            self.process.__exit__(exc_type, exc, traceback)
            self.process = None

    def read(self, oid: str) -> bytes:
        """Request one immutable blob and consume precisely its framed binary response."""
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid):
            raise ValueError("Invalid Git blob ID")
        if oid in self.cached:
            self.cached.move_to_end(oid)
            return self.cached[oid]
        if self.process is None:
            self.process = subprocess.Popen(  # noqa: S603
                ["git", "-C", str(self.repo), "cat-file", "--batch"],  # noqa: S607
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        process = self.process
        try:
            if process.stdin is None or process.stdout is None:
                raise OSError("Git blob process pipes were not created")
            process.stdin.write(oid.encode("ascii") + b"\n")
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise ValueError("Git blob unavailable or unexpected object type")
            size = int(header[2])
            if size < 0:
                raise ValueError("Invalid Git blob size")
            raw = process.stdout.read(size)
            if len(raw) != size or process.stdout.read(1) != b"\n":
                raise ValueError("Truncated Git blob response")
            if self.max_bytes and 0 < len(raw) <= self.max_bytes:
                while self.cached and (self.bytes_used + len(raw) > self.max_bytes or len(self.cached) >= 4096):
                    _, discarded = self.cached.popitem(last=False)
                    self.bytes_used -= len(discarded)
                self.cached[oid] = raw
                self.bytes_used += len(raw)
            return raw
        except (OSError, ValueError):
            # A framing or pipe failure must never desynchronize a subsequent request.
            if process.poll() is None:
                process.kill()
            process.__exit__(None, None, None)
            self.process = None
            raise

    def lines(self, oid: str, mode: str) -> list[bytes]:
        """Apply the provenance collector's original regular UTF-8 text policy."""
        return text_lines(self.read(oid)) if mode.startswith("100") else []


def text_lines(raw: bytes) -> list[bytes]:
    """Preserve the exact existing binary, encoding and line-splitting rules."""
    if b"\0" in raw:
        return []
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return []
    return raw.splitlines(keepends=True)


def shareable_blobs(repo: Path) -> bool:
    """Check that object IDs are immutable under the repository's active replacement policy."""
    if "GIT_REPLACE_REF_BASE" in os.environ:
        return False
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(repo), "for-each-ref", "--format=%(refname)", "refs/replace"],  # noqa: S607
            capture_output=True,
            check=True,
        )
        return not result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
