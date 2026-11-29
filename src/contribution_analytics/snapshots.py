"""Immutable processed generations, atomic publication, and local writer exclusion."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

FILES = ("commits.csv", "files.csv", "loc.csv", "metadata.json")


def snapshot_path(output: Path) -> Path:
    """Resolve one immutable generation or an existing legacy processed directory."""
    marker = output / "CURRENT"
    if marker.is_file():
        generation = marker.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9a-f]{32}", generation):
            raise ValueError("Invalid processed snapshot marker")
        output = output / "snapshots" / generation
    if not all((output / name).is_file() for name in FILES):
        raise FileNotFoundError("No complete processed snapshot")
    return output


def atomic_text(path: Path, content: str) -> None:
    """Replace a marker only after its complete contents have been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


@contextmanager
def new_snapshot(output: Path):
    """Write an isolated generation; failed writes leave the previous generation readable."""
    generation = uuid.uuid4().hex
    folder = output / "snapshots" / generation
    folder.mkdir(parents=True, mode=0o700)
    try:
        yield folder
        if not all((folder / name).is_file() for name in FILES):
            raise ValueError("Incomplete processed snapshot")
        atomic_text(output / "CURRENT", generation + "\n")
    except BaseException:
        # A reader may already have resolved a successfully published marker; never delete it.
        marker = output / "CURRENT"
        if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != generation:
            shutil.rmtree(folder, ignore_errors=True)
        raise


@contextmanager
def exclusive_lock(path: Path):
    """Take a nonblocking cross-platform advisory lock, released on process exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Another local analytics writer is already active.") from None
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Another local analytics writer is already active.") from None
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
