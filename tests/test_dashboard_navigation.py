"""Exercise all sidebar routes with real local Git history and deterministic GitHub observations."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import plotly.graph_objects as go
import pytest
import yaml
from PIL import Image

import main
from contribution_analytics import actions, correlation, github
from contribution_analytics.charts import png_bytes
from contribution_analytics.dashboards import DASHBOARDS
from contribution_analytics.research import SPECS

BASE_TITLES = {
    "Overview": "Navigation Fixture",
    "Contributions Calendar": "Project-derived activity calendar",
    "Contributors": "Contributor comparison",
    "Git Commits": "Git commits",
    "Lines of Code": "Current codebase size vs historical churn",
    "Code Ownership": "Code ownership",
    "Pull Requests": "Pull Requests",
    "Issues": "Issues",
    "Repository Comparison": "Repository comparison",
    "Project Comparison": "Project comparison",
    "Languages": "Languages",
    "Files and Modules": "Files and modules",
    "Collaboration": "Collaboration",
    "Historical Trends": "Historical trends",
    "Data Explorer": "Data explorer",
    "Export Reports": "Export reports",
    "Configuration / Data Sources": "Configuration / data sources",
    "Repository Activity": "Repository activity",
    "Contributor Insights": "Contributor insights",
    "Code Evolution": "Code evolution and churn",
    "Churn & Rework": "Churn & Rework",
    "Commit Patterns": "Commit patterns",
    "Metric Definitions": "Metric definitions and coverage",
    "CI / CD": "GitHub Actions reliability",
    "Code Quality": "Static Python code quality",
}
TITLES = {**BASE_TITLES, **{name: name for name in DASHBOARDS}}


def fixture_git(repository: Path, *args: str, date: str | None = None, author: str = "Ada") -> str:
    """Run Git locally with deterministic author and committer dates."""
    env = dict(os.environ)
    env.update(GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=f"{author.lower()}@example.test")
    env.update(GIT_COMMITTER_NAME=author, GIT_COMMITTER_EMAIL=f"{author.lower()}@example.test")
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.run(
        ["git", "-C", str(repository), *args], check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def create_repository(repository: Path, *, empty: bool = False) -> str:
    """Build a mixed source/test history with commits from two contributors."""
    repository.mkdir()
    fixture_git(repository, "init", "-b", "main")
    if empty:
        return fixture_git(repository, "commit", "--allow-empty", "-m", "chore: empty", date="2025-01-01T12:00:00Z")
    (repository / "src").mkdir()
    (repository / "tests").mkdir()
    (repository / "src" / "sample.py").write_text('def greet():\n    """Greet."""\n    return 1\n', encoding="utf-8")
    (repository / "tests" / "test_sample.py").write_text("def test_greet():\n    assert True\n", encoding="utf-8")
    (repository / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (repository / "README.md").write_text(repository.name + "\n", encoding="utf-8")
    fixture_git(repository, "add", ".")
    fixture_git(repository, "commit", "-m", "feat(core): init", date="2025-01-01T12:00:00Z")
    (repository / "src" / "sample.py").write_text('def greet():\n    """Greet."""\n    return 2\n', encoding="utf-8")
    (repository / "tests" / "test_sample.py").write_text("def test_greet():\n    assert 2 > 1\n", encoding="utf-8")
    fixture_git(repository, "add", ".")
    fixture_git(repository, "commit", "-m", "fix(core): update", date="2025-01-08T12:00:00Z", author="Grace")
    return fixture_git(repository, "rev-parse", "HEAD")


def build_dashboard_fixture(tmp_path: Path, monkeypatch) -> Path:
    """Collect real Git data and offline API fixtures through the production analysis pipeline."""
    root = Path(__file__).resolve().parents[1]
    project = tmp_path / "dashboard"
    project.mkdir()
    shutil.copyfile(root / "app.py", project / "app.py")
    shutil.copytree(root / "src", project / "src")
    repositories = {}
    heads = {}
    for name in ("backend", "frontend", "isolated", "empty"):
        path = tmp_path / name
        heads[name] = create_repository(path, empty=name == "empty")
        repositories[name] = {"path": str(path), "github": f"Owner/{name}"}
    settings = project / "settings.yaml"
    settings.write_text(
        yaml.safe_dump(
            {
                "display_name": "Navigation Fixture",
                "tabs": {
                    "CCDSIAA": {"repositories": {name: repositories[name] for name in ("backend", "frontend")}},
                    "Other": {"repositories": {"isolated": repositories["isolated"]}},
                    "Empty files": {"repositories": {"empty": repositories["empty"]}},
                },
                "timezone": "UTC",
                "github_contributor_logins": {"Ada": ["ada"], "Grace": ["grace"]},
                "github_enabled": True,
                "github_deep_enabled": True,
                "github_actions_enabled": True,
                "rework_enabled": True,
                "ownership_enabled": True,
                "code_quality_enabled": True,
                "png_on_demand": True,
            }
        ),
        encoding="utf-8",
    )

    def pages(endpoint, **_kwargs):
        """Return complete, nonempty issue, pull, review, release and workflow observations."""
        if "/empty/" in endpoint:
            return []
        if "/actions/runs?" in endpoint:
            return [
                {
                    "id": 1,
                    "workflow_id": 10,
                    "status": "completed",
                    "conclusion": "success",
                    "run_attempt": 1,
                    "created_at": "2025-01-08T12:00:00Z",
                    "run_started_at": "2025-01-08T12:01:00Z",
                    "updated_at": "2025-01-08T12:02:00Z",
                }
            ]
        if "/reviews?" in endpoint:
            return [
                {
                    "id": 1,
                    "submitted_at": "2025-01-07T12:00:00Z",
                    "state": "APPROVED",
                    "user": {"login": "grace"},
                }
            ]
        if "/releases?" in endpoint:
            return [{"id": 1, "tag_name": "v1", "published_at": "2025-01-08T12:00:00Z", "draft": False}]
        if "/issues?" in endpoint or "/pulls?" in endpoint:
            return [
                {
                    "id": 1,
                    "number": 1,
                    "state": "closed",
                    "created_at": "2025-01-01T12:00:00Z",
                    "closed_at": "2025-01-08T12:00:00Z",
                    "merged_at": "2025-01-08T12:00:00Z" if "/pulls?" in endpoint else None,
                    "updated_at": "2025-01-08T12:00:00Z",
                    "user": {"login": "ada"},
                    "labels": [{"name": "bug"}],
                }
            ]
        raise AssertionError(f"Unexpected API endpoint: {endpoint}")

    def detail(endpoint):
        """Return a measured PR size and its actual local merge SHA."""
        return {"additions": 2, "deletions": 2, "merge_commit_sha": heads[endpoint.split("/")[2]]}

    monkeypatch.setattr(main, "ROOT", project)
    monkeypatch.setattr(main, "github_status", lambda *_: {"state": "available", "reason": "offline fixture"})
    monkeypatch.setattr(main, "github_cache_scope", lambda: "offline-fixture")
    for module in (github, correlation, actions):
        monkeypatch.setattr(module, "api_pages", pages)
    monkeypatch.setattr(correlation, "api_object", detail)
    main.analyze(argparse.Namespace(config=str(settings), repo="all", display_name="Navigation Fixture"))
    monkeypatch.setenv("CONTRIBUTION_ANALYTICS_CONFIG", str(settings))
    return project


@pytest.fixture
def dashboard_project(tmp_path, monkeypatch):
    """Provide a fully analyzed offline dashboard project."""
    return build_dashboard_fixture(tmp_path, monkeypatch)


def check_page(app, page: str, *, expect_charts: bool = True) -> None:
    """Assert the selected page alone owns its heading and expected metric sections."""
    assert not app.exception, (page, [str(error) for error in app.exception])
    assert not app.error, (page, [error.value for error in app.error])
    assert app.sidebar.radio(key="page_selector").value == page
    assert [title.value for title in app.title] == [TITLES[page]], page
    if page in DASHBOARDS:
        expected = {spec.title for spec in SPECS if spec.key in DASHBOARDS[page].metrics}
        assert expected <= {header.value for header in app.subheader}, page
    figures = [go.Figure(json.loads(element.proto.spec)) for element in app.get("plotly_chart")]
    assert all(figure.layout.title.text for figure in figures), page
    if expect_charts and page not in {
        "Data Explorer",
        "Export Reports",
        "Configuration / Data Sources",
        "Metric Definitions",
        "Dependency Health",
    }:
        assert figures, page
    assert len({figure.layout.title.text for figure in figures}) == len(figures), page


def test_every_sidebar_section_changes_rendered_content(dashboard_project):
    """Navigate every section in one Streamlit session and revisit prior selections."""
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=60)
    app.query_params["tab"] = "CCDSIAA"
    app.run()
    assert app.sidebar.radio(key="page_selector").options == list(TITLES)
    check_page(app, "Overview")
    rendered = set()
    exhaustive = os.environ.get("CONTRIBUTION_ANALYTICS_EXHAUSTIVE_PNG") == "1"
    for page in [*TITLES, "Engineering Knowledge Risk", "Configuration / Data Sources", "Test Quality and Coverage"]:
        app.sidebar.radio(key="page_selector").set_value(page).run()
        check_page(app, page)
        assert app.query_params["page"] in (page, [page])
        assert app.query_params["tab"] in ("CCDSIAA", ["CCDSIAA"])
        if exhaustive:
            for element in app.get("plotly_chart"):
                payload = element.proto.spec
                digest = hashlib.sha256(payload.encode()).hexdigest()
                if digest in rendered:
                    continue
                figure = go.Figure(json.loads(payload))
                print(f"Checking PNG: {page} / {figure.layout.title.text}", flush=True)
                with Image.open(BytesIO(png_bytes(figure))) as image:
                    assert image.format == "PNG" and image.width == 4800
                    image.verify()
                rendered.add(digest)
    if exhaustive:
        assert rendered
        print(f"Verified {len(rendered)} distinct rendered chart PNGs.", flush=True)
    # Switch a real tab selector in the same session, preserving the page and resetting filters.
    app.segmented_control(key="tab_selector").set_value("Other").run()
    check_page(app, "Test Quality and Coverage")
    assert app.query_params["tab"] in ("Other", ["Other"])
    repositories = next(widget for widget in app.sidebar.multiselect if widget.label == "Repositories")
    assert repositories.value == ["isolated"]
    for page in TITLES:
        app.sidebar.radio(key="page_selector").set_value(page).run()
        check_page(app, page)
    app.segmented_control(key="tab_selector").set_value("Empty files").run()
    check_page(app, "Test Quality and Coverage", expect_charts=False)
    for page in TITLES:
        app.sidebar.radio(key="page_selector").set_value(page).run()
        check_page(app, page, expect_charts=False)
    # A browser reload from the URL must open the same section directly.
    reopened = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=60)
    reopened.query_params["tab"] = "Other"
    reopened.query_params["page"] = "Engineering Knowledge Risk"
    reopened.run()
    check_page(reopened, "Engineering Knowledge Risk")
    assert reopened.query_params["tab"] in ("Other", ["Other"])
    repositories = next(widget for widget in reopened.sidebar.multiselect if widget.label == "Repositories")
    assert repositories.value == ["isolated"]


def test_empty_history_and_current_file_scope(dashboard_project):
    """Current tracked-file analytics remain available without matching historical commits."""
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=60)
    app.query_params.update(tab="CCDSIAA", page="Lines of Code", start="2025-01-02", end="2025-01-03")
    app.run()
    check_page(app, "Lines of Code")
    charts = [go.Figure(json.loads(element.proto.spec)).layout.title.text for element in app.get("plotly_chart")]
    assert "Current physical LoC by language" in charts
    app.sidebar.radio(key="page_selector").set_value("Contributions Calendar").run()
    check_page(app, "Contributions Calendar", expect_charts=False)
    assert any("No commits match" in warning.value for warning in app.warning)
    empty = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=60)
    empty.query_params.update(tab="Empty files", page="Lines of Code")
    empty.run()
    check_page(empty, "Lines of Code", expect_charts=False)
    assert any("no plottable observations" in info.value for info in empty.info)


def test_section_png_zip_matches_rendered_charts_and_invalidates_on_navigation(dashboard_project):
    """Render a real calendar PNG and never offer its archive for a different section."""
    testing = pytest.importorskip("streamlit.testing.v1")
    pytest.importorskip("kaleido")
    app = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=120)
    app.query_params.update(tab="CCDSIAA", page="Contributions Calendar")
    app.run()
    check_page(app, "Contributions Calendar")
    app.sidebar.button(key="prepare-section-assets").click().run()
    check_page(app, "Contributions Calendar")
    _, data = app.session_state["section_assets"]
    with ZipFile(BytesIO(data)) as archive:
        assert len(archive.namelist()) == 1
        with Image.open(BytesIO(archive.read(archive.namelist()[0]))) as image:
            assert image.format == "PNG" and image.width == 4800
            image.verify()
    assert any("Download current section PNG" in str(item.proto) for item in app.get("download_button"))
    app.sidebar.radio(key="page_selector").set_value("Overview").run()
    assert not any("Download current section PNG" in str(item.proto) for item in app.get("download_button"))
    check_page(app, "Overview")


def test_contributor_profile_changes_identity_and_preserves_scope(dashboard_project):
    """Switch contributor and GitHub account selectors in a real Streamlit session."""
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(dashboard_project / "app.py"), default_timeout=60)
    app.query_params.update(tab="CCDSIAA", page="Contributors")
    app.run()
    check_page(app, "Contributors")
    # The provenance snapshot can extend the date range past the fixture activity year.
    year = next(widget for widget in app.selectbox if widget.label == "Activity year")
    year.set_value(2025).run()
    check_page(app, "Contributors")
    metrics = {metric.label: metric.value for metric in app.metric}
    assert [metrics[label] for label in ("Commits", "Code review", "Issues", "Pull requests")] == ["2", "0", "2", "2"]
    profile = next(widget for widget in app.selectbox if widget.label == "Contributor profile")
    profile.set_value("Grace").run()
    check_page(app, "Contributors")
    assert next(widget for widget in app.selectbox if widget.label == "Activity year").value == 2025
    metrics = {metric.label: metric.value for metric in app.metric}
    assert [metrics[label] for label in ("Commits", "Code review", "Issues", "Pull requests")] == ["2", "2", "0", "0"]
    chart_titles = [go.Figure(json.loads(element.proto.spec)).layout.title.text for element in app.get("plotly_chart")]
    assert "Activity overview — Grace" in chart_titles and "Activity overview — Ada" not in chart_titles
    accounts = next(widget for widget in app.multiselect if widget.label == "Linked GitHub accounts")
    assert accounts.value == ["grace"]
    accounts.set_value([]).run()
    check_page(app, "Contributors")
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Commits"] == "2" and metrics["Code review"] == "N/A"
    # GitHub-only activity can still be shown even when local commits are not linked.
    profile = next(widget for widget in app.selectbox if widget.label == "Contributor profile")
    github_only = "GitHub-only account (no linked Git author)"
    profile.set_value(github_only).run()
    check_page(app, "Contributors")
    assert next(widget for widget in app.selectbox if widget.label == "Contributor profile").value == github_only
    accounts = next(widget for widget in app.multiselect if widget.label == "Linked GitHub accounts")
    accounts.set_value(["ada"]).run()
    check_page(app, "Contributors")
    metrics = {metric.label: metric.value for metric in app.metric}
    assert next(widget for widget in app.selectbox if widget.label == "Contributor profile").value == github_only
    assert [metrics[label] for label in ("Commits", "Code review", "Issues", "Pull requests")] == ["N/A", "0", "2", "2"]
    chart_titles = [go.Figure(json.loads(element.proto.spec)).layout.title.text for element in app.get("plotly_chart")]
    assert "Activity overview — ada" in chart_titles
    assert not any("authored commits —" in title for title in chart_titles if title)
    profile = next(widget for widget in app.selectbox if widget.label == "Contributor profile")
    profile.set_value("Ada").run()
    check_page(app, "Contributors")
    assert next(widget for widget in app.selectbox if widget.label == "Activity year").value == 2025
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Commits"] == "2"
