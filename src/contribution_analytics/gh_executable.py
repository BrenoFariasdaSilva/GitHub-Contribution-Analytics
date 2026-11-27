"""Locate the optional project-local or system GitHub CLI without Python dependencies."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def local_gh(root: Path) -> Path:
    """Return the managed binary path for the current operating system."""
    return root / ".tools" / "github-cli" / ("gh.exe" if os.name == "nt" else "gh")


def gh_executable(root: Path) -> str | None:
    """Prefer an explicitly installed managed binary; otherwise search PATH."""
    managed = local_gh(root)
    return str(managed) if managed.is_file() else shutil.which("gh")
