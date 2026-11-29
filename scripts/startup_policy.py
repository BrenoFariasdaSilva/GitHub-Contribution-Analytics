"""Run compatible-cache detection in the project's configured virtual environment."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contribution_analytics.config import config_path, load_config  # noqa: E402
from contribution_analytics.github import github_cache_scope  # noqa: E402
from contribution_analytics.startup_policy import compatible_snapshot  # noqa: E402


def main() -> None:
    """Exit successfully only when the explicitly configured background mode is safe."""
    config = load_config(config_path(None, ROOT))
    if "--performance" in sys.argv[1:]:
        raise SystemExit(0 if config["performance_history_enabled"] else 1)
    if config["startup_mode"] != "stale_while_revalidate":
        raise SystemExit(1)
    scope = github_cache_scope() if config["github_enabled"] else None
    raise SystemExit(0 if compatible_snapshot(ROOT, config, scope) else 1)


if __name__ == "__main__":
    main()
