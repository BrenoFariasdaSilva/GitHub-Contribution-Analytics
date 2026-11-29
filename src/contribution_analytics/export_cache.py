"""Content-addressed report groups with atomic individual file replacement."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from contribution_analytics.disk_cache import fingerprint, read_cache, write_cache


def file_digest(path: Path) -> str:
    """Hash file content without relying on mutable filesystem timestamps."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def code_version(root: Path) -> str:
    """Invalidate report manifests after any analytics source or dependency declaration changes."""
    files = sorted(
        [root / "main.py", root / "requirements.txt", *(root / "src" / "contribution_analytics").rglob("*.py")]
    )
    return fingerprint(
        [
            sys.version,
            pd.__version__,
            [(str(path.relative_to(root)), file_digest(path)) for path in files if path.is_file()],
        ]
    )


def group_signature(scoped, *policy) -> str:
    """Hash exact data, dtypes, metadata and policy, including observation timestamps."""
    frames = scoped[:3]
    return fingerprint(
        [
            [
                (list(map(str, frame.dtypes)), hashlib.sha256(frame.to_csv(index=False).encode()).hexdigest())
                for frame in frames
            ],
            scoped[3],
            policy,
        ]
    )


def safe_output(output: Path, name: str) -> Path:
    """Reject paths outside the intended report root, including symlink escapes."""
    path = output / name
    if Path(name).is_absolute() or not path.resolve().is_relative_to(output.resolve()):
        raise ValueError("Invalid report manifest path")
    return path


def cached_paths(output: Path, manifest: Path, signature: str) -> list[Path] | None:
    """Reuse a complete group only if every expected file still has its recorded digest."""
    records = read_cache(manifest, signature)
    if not records:
        return None
    try:
        paths = [safe_output(output, name) for name in records]
        return paths if all(file_digest(path) == records[str(path.relative_to(output))] for path in paths) else None
    except (OSError, ValueError, KeyError):
        return None


def export_group(
    output: Path,
    manifest: Path,
    signature: str,
    produce: Callable[[Path], list[Path]],
    *,
    reuse: bool,
    progress: Callable[[str], None],
) -> list[Path]:
    """Skip a validated unchanged group; publish changed bytes individually and last commit the manifest."""
    if reuse and (existing := cached_paths(output, manifest, signature)) is not None:
        progress(f"Reused {len(existing)} validated report files; calculation skipped.")
        return existing
    output.mkdir(parents=True, exist_ok=True)
    records = {}
    changed = 0
    with tempfile.TemporaryDirectory(prefix=".report-stage-", dir=output.parent) as temporary:
        stage = Path(temporary)
        generated = produce(stage)
        for source in generated:
            name = str(source.relative_to(stage))
            target = safe_output(output, name)
            digest = file_digest(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not reuse or not target.is_file() or file_digest(target) != digest:
                os.replace(source, target)
                changed += 1
            records[name] = digest
    if not write_cache(manifest, signature, records):
        progress("Could not persist export manifest; reports still available.")
    progress(f"{changed}/{len(records)} report files updated; unchanged bytes preserved.")
    return [safe_output(output, name) for name in records]
