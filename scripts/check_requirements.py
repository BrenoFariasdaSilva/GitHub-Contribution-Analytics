"""Check the installed virtual environment without accessing package indexes."""

from __future__ import annotations

import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.setup_cache import environment_signature, mark, verified  # noqa: E402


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


def verify_environment(requirements: Path, *, fresh: bool = False) -> bool:
    """Reuse an exact installed-metadata match or perform both requirement and pip checks."""
    stamp = ROOT / "data" / "cache" / "setup" / "requirements.json"
    signature = environment_signature(requirements)
    if not fresh and verified(stamp, signature):
        return True
    if not satisfied(requirements):
        return False
    result = subprocess.run([sys.executable, "-m", "pip", "check"], check=False)
    if result.returncode == 0:
        mark(stamp, signature)
        return True
    return False


if __name__ == "__main__":
    args = sys.argv[1:]
    raise SystemExit(0 if len(args) in (1, 2) and verify_environment(Path(args[0]), fresh="--fresh" in args) else 1)
