"""Regression coverage for null lifecycle timestamps and complete tab exports."""

import argparse
import json
import subprocess
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml

import main
from contribution_analytics import actions, correlation, github
from contribution_analytics.calendar_dates import calendar_mask
from contribution_analytics.config import load_config
from contribution_analytics.lifecycle import issue_lifecycle, pr_lifecycle
from contribution_analytics.metrics import filter_commits
from contribution_analytics.workspaces import tab_export_dir


def record(number, created, closed=None, merged=None, bot=False):
    """Construct a normalized cached record with optional lifecycle timestamps."""
    return {
        "number": number,
        "author": "ci[bot]" if bot else "alice",
        "is_bot": bot,
        "state": "merged" if merged else "closed" if closed else "open",
        "created_at": created,
        "closed_at": closed,
        "merged_at": merged,
    }


@pytest.mark.parametrize("kind,calculate", [("issues", issue_lifecycle), ("pulls", pr_lifecycle)])
@pytest.mark.parametrize(
    "rows,humans_only,expected",
    [
        ([], False, 0),
        ([record(1, "2025-01-02T01:00:00Z")], False, 1),
        ([record(1, "2025-01-02T01:00:00Z", bot=True)], True, 0),
    ],
)
def test_no_resolution_dates(kind, calculate, rows, humans_only, expected):
    """Available empty and open-only snapshots produce zero events, not a date dtype exception."""
    ctx = SimpleNamespace(
        metadata=[
            {
                "name": "r",
                "github": {
                    "fetched_at": "2025-01-05T00:00:00Z",
                    kind: {"state": "available", "reason": "ok", "records": rows},
                },
            }
        ],
        repositories=["r"],
        timezone="America/Sao_Paulo",
        humans_only=humans_only,
        start=date(2025, 1, 1),
        end=date(2025, 1, 1),
    )
    result = calculate(ctx).iloc[0]
    assert result.opened == result.currently_open == expected
    assert result.resolved == result.resolution_n == 0
    assert pd.isna(result.resolution_median_hours)
    assert result.open_age_n == expected
    if kind == "pulls":
        assert result.merged == result.closed_without_merge == result.merge_cycle_n == 0
        assert pd.isna(result.merge_pct)


@pytest.mark.parametrize("kind,calculate", [("issues", issue_lifecycle), ("pulls", pr_lifecycle)])
def test_resolution_local_date_boundaries(kind, calculate):
    """Both endpoints are inclusive local dates; UTC-midnight-adjacent events are counted correctly."""
    rows = [
        record(1, "2025-01-01T02:00:00Z", "2025-01-01T03:00:00Z"),
        record(2, "2025-01-01T03:00:00Z", "2025-01-02T02:59:59Z", "2025-01-02T02:59:59Z" if kind == "pulls" else None),
        record(3, "2025-01-01T04:00:00Z", "2025-01-02T03:00:00Z"),
        record(4, "2025-01-02T01:00:00Z"),
    ]
    ctx = SimpleNamespace(
        metadata=[
            {
                "name": "r",
                "github": {
                    "fetched_at": "2025-01-05T00:00:00Z",
                    kind: {"state": "available", "reason": "ok", "records": rows},
                },
            }
        ],
        repositories=["r"],
        timezone="America/Sao_Paulo",
        humans_only=False,
        start=date(2025, 1, 1),
        end=date(2025, 1, 1),
    )
    result = calculate(ctx).iloc[0]
    assert result.opened == 3 and result.resolved == result.resolution_n == 2
    assert result.currently_open == result.open_age_n == 1
    if kind == "pulls":
        assert result.merged == result.closed_without_merge == 1
        assert result.merge_pct == 50 and result.merge_cycle_n == 1


def test_calendar_mask_skipped_midnight_and_optional_bounds():
    """Local dates remain inclusive when daylight saving skips midnight."""
    day = date(2018, 11, 4)
    timestamps = pd.Series(
        ["2018-11-04T02:59:59Z", "2018-11-04T03:00:00Z", "2018-11-05T01:59:59Z", "2018-11-05T02:00:00Z", None],
        index=[7, 7, 9, 10, 11],
    )
    tz = "America/Sao_Paulo"
    assert calendar_mask(timestamps, tz, day, day).tolist() == [False, True, True, False, False]
    assert calendar_mask(timestamps, tz, start=day).tolist() == [False, True, True, True, False]
    assert calendar_mask(timestamps, tz, end=day).tolist() == [True, True, True, False, False]
    assert calendar_mask(timestamps, tz, day, day).index.equals(timestamps.index)


def test_commit_and_event_filters_without_observations():
    """Empty selections and missing commit dates do not crash the shared date filters."""
    day = date(2025, 1, 1)
    commits = pd.DataFrame({"repo": ["r"], "author_date": [pd.NaT]})
    assert filter_commits(commits, ["r"], start=day, end=day).empty
    assert filter_commits(commits, [], start=day, end=day).empty
    records = pd.DataFrame(columns=github.COLUMNS)
    assert github.filter_events(records, "issues", "UTC", day, day).empty
    assert github.filter_events(records, "pulls", "UTC", day, day).empty


def test_analyze_export_all_collectors_with_open_only_and_empty_repositories(tmp_path, monkeypatch):
    """Exercise real Git analysis and all tab exports with all collectors enabled and mocked GitHub API."""
    tabs = {}
    for name in ("open-only", "empty", "mixed"):
        repository = tmp_path / name
        repository.mkdir()
        for arguments in [
            ("init", "-b", "main"),
            ("config", "user.name", "Alice"),
            ("config", "user.email", "alice@example.test"),
        ]:
            subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True)
        (repository / "sample.py").write_text(
            'def greet():\n    """Return a greeting."""\n    return 1\n', encoding="utf-8"
        )
        subprocess.run(["git", "-C", str(repository), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-m", "feat: init"], check=True, capture_output=True)
        tabs[name] = {"repositories": {name: {"path": str(repository), "github": f"Owner/{name}"}}}
    settings = tmp_path / "settings.yaml"
    config = {
        "tabs": tabs,
        "timezone": "America/Sao_Paulo",
        "github_enabled": True,
        "github_deep_enabled": True,
        "github_actions_enabled": True,
        "rework_enabled": True,
        "ownership_enabled": True,
        "code_quality_enabled": True,
    }
    settings.write_text(yaml.safe_dump(config), encoding="utf-8")

    def pages(endpoint, **kwargs):
        """Return valid GitHub pages, including repositories with no closure timestamps."""
        if "labels=bug" in endpoint or "/releases?" in endpoint or "/reviews?" in endpoint:
            return []
        if "/actions/runs?" in endpoint:
            return []
        if "/empty/" in endpoint:
            return []
        rows = [
            {
                "number": 1,
                "state": "open",
                "created_at": "2025-01-01T00:00:00Z",
                "closed_at": None,
                "merged_at": None,
                "user": {"login": "alice"},
            }
        ]
        if "/mixed/" in endpoint:
            rows.append(
                {
                    "number": 2,
                    "state": "closed",
                    "created_at": "2025-01-01T00:00:00Z",
                    "closed_at": "2025-01-03T00:00:00Z",
                    "merged_at": "2025-01-03T00:00:00Z" if "/pulls?" in endpoint else None,
                    "user": {"login": "alice"},
                }
            )
        return rows

    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "github_status", lambda *_: {"state": "available", "reason": "fixture"})
    for module in (github, correlation, actions):
        monkeypatch.setattr(module, "api_pages", pages)
    monkeypatch.setattr(correlation, "api_object", lambda _: {"additions": 10, "deletions": 2})
    args = argparse.Namespace(config=str(settings), repo="all", display_name="Analytics")
    main.analyze(args)
    main.export(args)
    loaded = load_config(settings)
    for name, count in [("open-only", 1), ("empty", 0), ("mixed", 1)]:
        output = tab_export_dir(tmp_path, loaded, name) / "json"
        for filename in ("issue_lifecycle", "pr_lifecycle"):
            result = json.loads((output / f"{filename}.json").read_text(encoding="utf-8"))[0]
            assert result["repo"] == name and result["currently_open"] == count
            assert result["resolved"] == (1 if name == "mixed" else 0)
            if name != "mixed":
                assert result["resolution_median_hours"] is None
    comparison = json.loads((tmp_path / "exports/comparison/json/project_comparison.json").read_text())
    assert len(comparison) == 3
