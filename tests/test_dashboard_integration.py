"""Render actual Streamlit pages against a synthetic local repository."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


def test_dashboard_disabled_collectors(tmp_path, monkeypatch):
    """The dashboard gives exact YAML instructions instead of invented zero metrics."""
    testing = pytest.importorskip("streamlit.testing.v1")
    root = Path(__file__).resolve().parents[1]
    project = tmp_path / "dashboard"
    project.mkdir()
    for name in ("app.py", "main.py"):
        shutil.copyfile(root / name, project / name)
    shutil.copytree(root / "src", project / "src")
    repository = tmp_path / "repository"
    repository.mkdir()
    for args in [("init", "-b", "main"), ("config", "user.name", "Ada"), ("config", "user.email", "ada@example.test")]:
        subprocess.run(["git", "-C", str(repository), *args], check=True, capture_output=True)
    (repository / "sample.py").write_text("print(1)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repository), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repository), "commit", "-m", "feat: init"], check=True, capture_output=True)
    settings = {
        "repositories": {"sample": {"path": str(repository)}},
        "github_enabled": False,
        "rework_enabled": False,
        "timezone": "UTC",
    }
    (project / "settings.yaml").write_text(yaml.safe_dump(settings), encoding="utf-8")
    subprocess.run(
        [sys.executable, str(project / "main.py"), "analyze", "--repo", "all"],
        check=True,
        cwd=project,
        capture_output=True,
    )
    monkeypatch.setenv("CONTRIBUTION_ANALYTICS_CONFIG", str(project / "settings.yaml"))
    app = testing.AppTest.from_file(str(project / "app.py"), default_timeout=60)
    app.query_params["page"] = "Churn & Rework"
    app.run()
    assert not app.exception
    assert any("rework_enabled: true" in str(code.proto) for code in app.get("code"))
    app.sidebar.radio(key="page_selector").set_value("Issues").run()
    assert not app.exception
    assert any("github_enabled: true" in str(code.proto) for code in app.get("code"))
