"""Tests for redacted and escaped report exports."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from contribution_analytics.branding import Branding
from contribution_analytics.metrics import export_all
from contribution_analytics.privacy import public_metadata


def test_export_html_escapes_title_and_metadata_hides_paths(tmp_path: Path) -> None:
    """Reports escape HTML and JSON metadata does not expose local paths."""
    commits = pd.DataFrame(columns=["sha", "contributor", "is_merge", "additions", "deletions", "author_date"])
    files = pd.DataFrame()
    loc = pd.DataFrame(columns=["path", "physical_loc", "language"])
    paths = export_all(
        tmp_path, commits, files, loc, [{"name": "sample", "path": "/private/path"}], Branding("<Unsafe>", "safe")
    )
    report = next(path for path in paths if path.suffix == ".html")
    assert "&lt;Unsafe&gt;" in report.read_text(encoding="utf-8")
    metadata = (tmp_path / "exports" / "json" / "analysis_metadata.json").read_text(encoding="utf-8")
    assert "/private/path" not in metadata


def test_kaleido_renders_png_bytes() -> None:
    """The supported Plotly and Kaleido stack produces a valid PNG signature."""
    image = go.Figure(go.Bar(x=["A", "B"], y=[1, 2])).to_image(format="png", width=640, height=480)
    assert image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) > 1_000


def test_public_metadata_hides_local_repository_paths() -> None:
    """Dashboard metadata must not reveal private repository locations."""
    assert public_metadata([{"name": "api", "path": "/private/path"}]) == [{"name": "api"}]


def test_github_exports_are_scoped_and_distinguish_unavailable(tmp_path: Path) -> None:
    """Tab exports retain per-endpoint coverage, never leak another tab or expose private paths."""
    import json

    from contribution_analytics.github import normalize_records

    commits = pd.DataFrame(columns=["sha", "contributor", "is_merge", "additions", "deletions", "author_date"])
    files = pd.DataFrame()
    loc = pd.DataFrame(columns=["path", "physical_loc", "language"])
    records = normalize_records(
        [
            {
                "number": 1,
                "state": "closed",
                "created_at": "2025-01-01T00:00:00Z",
                "closed_at": "2025-01-02T00:00:00Z",
                "user": {"login": "alice"},
            }
        ],
        "issues",
        [],
    )
    metadata = [
        {
            "name": "visible",
            "path": "/private/path",
            "github": {
                "repository": "Org/visible",
                "fetched_at": "2025-01-03T00:00:00Z",
                "issues": {"state": "available", "reason": "ok", "records": records},
                "pulls": {"state": "unavailable", "reason": "denied", "records": []},
            },
        },
        {"name": "hidden", "github": {"repository": "Other/hidden"}},
    ]
    # Export callers pass scoped metadata, but the GitHub export also scopes by configured names.
    scoped = metadata[:1]
    export_all(
        tmp_path, commits, files, loc, scoped, Branding("Analytics", "safe"), repositories=["visible", "unprocessed"]
    )
    output = tmp_path / "exports" / "json"
    summary_data = json.loads((output / "analysis_metadata.json").read_text())
    assert summary_data["github"]["issues"]["state"] == "partial"
    assert summary_data["github"]["issues"]["total"] == 1
    assert summary_data["github"]["pulls"]["total"] is None
    assert len(json.loads((output / "github_issues_events.json").read_text())) == 2
    assert "hidden" not in (output / "github_issues_coverage.json").read_text()
    assert "/private/path" not in (output / "analysis_metadata.json").read_text()
    export_all(tmp_path, commits, files, loc, scoped, Branding("Analytics", "safe"), github_enabled=False)
    assert json.loads((output / "github_issues.json").read_text()) == []
    assert json.loads((output / "github_issues_coverage.json").read_text())[0]["state"] == "disabled"
