"""Produce Shields endpoint data from real coverage.py JSON totals."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

METRICS = {
    "coverage": ("coverage", "percent_covered"),
    "statements": ("statement coverage", "percent_statements_covered"),
    "branches": ("branch coverage", "percent_branches_covered"),
}


def badge(label: str, percent: float) -> dict:
    """Return a validated Shields endpoint response for one coverage percentage."""
    if isinstance(percent, bool) or not isinstance(percent, (int, float)) or not math.isfinite(percent):
        raise ValueError("Coverage must be a finite number")
    if not 0 <= percent <= 100:
        raise ValueError("Coverage must be between zero and 100")
    color = "brightgreen" if percent >= 90 else "green" if percent >= 80 else "yellow" if percent >= 60 else "red"
    return {"schemaVersion": 1, "label": label, "message": f"{percent:.1f}%", "color": color}


def write_badges(report: Path, destination: Path) -> None:
    """Validate all totals before publishing any badge endpoint files."""
    totals = json.loads(report.read_text(encoding="utf-8"))["totals"]
    if not totals.get("num_branches") or not totals.get("num_statements"):
        raise ValueError("A nonempty statement and branch coverage report is required")
    badges = {name: badge(label, totals[key]) for name, (label, key) in METRICS.items()}
    destination.mkdir(parents=True, exist_ok=True)
    for name, payload in badges.items():
        (destination / f"{name}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    """Read command-line report and output paths, then generate coverage endpoints."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    write_badges(args.report, args.destination)


if __name__ == "__main__":
    main()
