"""Generate deterministic fictional repositories and a normalized demo snapshot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from demo.site import generate_repositories  # noqa: E402


def main() -> None:
    """Generate repositories in an explicit output directory."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps({"commits": len(generate_repositories(args.output))}, sort_keys=True))


if __name__ == "__main__":
    main()
