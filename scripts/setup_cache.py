"""Small positive-only setup verification stamps, independent of Python package dependencies."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from contextlib import suppress
from importlib.metadata import PackageNotFoundError, distributions, version
from pathlib import Path
from time import time

MAX_AGE = 24 * 3600


def digest(value) -> str:
    """Fingerprint metadata without storing executable paths or package details in stamps."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def verified(path: Path, signature: str | None) -> bool:
    """Return true only for a matching successful check less than 24 hours old."""
    if signature is None:
        return False
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
        return row["signature"] == signature and 0 <= time() - row["at"] < MAX_AGE
    except (OSError, KeyError, ValueError, TypeError):
        return False


def mark(path: Path, signature: str | None) -> None:
    """Atomically save a successful check; failure to cache does not block startup."""
    if signature is None:
        return
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump({"signature": signature, "at": time()}, handle)
        os.replace(temporary, path)
    except OSError:
        pass
    finally:
        if temporary is not None:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)


def environment_signature(requirements: Path) -> str | None:
    """Detect installed metadata, interpreter or requirement changes before reusing pip check."""
    try:
        installed = sorted(
            (dist.metadata["Name"], dist.version, sorted(dist.requires or [])) for dist in distributions()
        )
        return digest(
            [
                str(Path(sys.executable).resolve()),
                sys.prefix,
                sys.version,
                requirements.read_text(encoding="utf-8"),
                installed,
            ]
        )
    except (OSError, ValueError, TypeError, KeyError):
        return None


def browser_signature() -> str | None:
    """Cache only when a recognized browser binary and renderer versions can be fingerprinted."""
    explicit = os.environ.get("BROWSER_PATH")
    if explicit:
        candidates = [Path(explicit)]
    else:
        names = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge")
        candidates = [Path(found) for name in names if (found := shutil.which(name))]
        candidates.extend(
            Path(name)
            for name in (
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            )
        )
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            if os.environ.get(variable):
                candidates.append(Path(os.environ[variable]) / "Google" / "Chrome" / "Application" / "chrome.exe")
                candidates.append(Path(os.environ[variable]) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    try:
        observed = []
        for candidate in candidates:
            if candidate.is_file():
                stat = candidate.stat()
                observed.append((str(candidate.resolve()), stat.st_size, stat.st_mtime_ns))
        if not observed:
            return None
        versions = [version(name) for name in ("plotly", "kaleido", "choreographer")]
        return digest([explicit, sys.version, sorted(set(observed)), versions])
    except (OSError, PackageNotFoundError):
        return None
