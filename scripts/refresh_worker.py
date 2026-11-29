"""Supervise the local refresh pipeline and publish a status for the running dashboard."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contribution_analytics.disk_cache import write_json  # noqa: E402
from contribution_analytics.snapshots import exclusive_lock  # noqa: E402


def status(stage: str) -> None:
    """Write only non-sensitive phase and timestamp information."""
    write_json(
        ROOT / "data" / "cache" / "refresh-status.json", {"stage": stage, "at": datetime.now(timezone.utc).isoformat()}
    )


def main() -> None:
    """Run a single local refresh under an OS-released supervisor lock."""
    with exclusive_lock(ROOT / "data" / "cache" / "refresh.lock"):
        try:
            status("analyzing")
            subprocess.run([sys.executable, "main.py", "analyze", "--repo", "all"], cwd=ROOT, check=True)
            status("exporting")
            subprocess.run([sys.executable, "main.py", "export", "--all"], cwd=ROOT, check=True)
        except BaseException:
            status("failed")
            raise
        else:
            status("complete")


if __name__ == "__main__":
    main()
