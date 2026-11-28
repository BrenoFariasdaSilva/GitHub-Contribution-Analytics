"""Check the installed virtual environment without accessing package indexes."""
from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def satisfied(path: Path) -> bool:
    """Check each direct requirement using installed metadata; unknown syntax triggers pip."""
    try:
        from packaging.requirements import Requirement

        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.partition(" #")[0].strip()
            if not line or line.startswith("#"):
                continue
            requirement = Requirement(line)
            if requirement.url or requirement.extras:
                return False
            if requirement.marker and not requirement.marker.evaluate():
                continue
            if not requirement.specifier.contains(version(requirement.name)):
                return False
        return True
    except (ImportError, OSError, ValueError, PackageNotFoundError):
        return False


if __name__ == "__main__":
    raise SystemExit(0 if len(sys.argv) == 2 and satisfied(Path(sys.argv[1])) else 1)
