"""Tests for repository group validation, navigation, and export isolation."""

import argparse
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

import main
from contribution_analytics.config import load_config
from contribution_analytics.git import save_data
from contribution_analytics.workspaces import (
    matching_file_changes,
    repository_tabs,
    resolve_tab,
    scope_data,
    switch_tab,
    tab_export_dir,
)


@pytest.fixture
def tab_config(tmp_path: Path) -> Path:
    """Create two tab groups with a deliberately colliding display slug."""
    path = tmp_path / "settings.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "tabs": {
                    "Group A": {"repositories": {"front": {"path": "/front"}, "back": {"path": "/back"}}},
                    "Group-A": {"repositories": {"other": {"path": "/other"}}},
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return path


def test_tab_configuration_preserves_repository_order_and_cli_names(tab_config: Path) -> None:
    """Tab definitions flatten into the existing CLI repository registry."""
    config = load_config(tab_config)
    tabs = repository_tabs(config)
    assert list(tabs.items()) == [("Group A", ["front", "back"]), ("Group-A", ["other"])]
    assert list(config["repositories"]) == ["front", "back", "other"]
    assert resolve_tab(tabs, "Group-A") == "Group-A"
    assert resolve_tab(tabs, "missing") == "Group A"
    assert repository_tabs({"repositories": {"repo": {}}}) == {"All repositories": ["repo"]}


def test_tabs_sort_case_insensitively_without_changing_names_or_members(tmp_path: Path) -> None:
    """Display order ignores case; original names, memberships and explicit selection survive."""
    path = tmp_path / "settings.yaml"
    groups = {
        "UTFome": {"repositories": {"backend": {"path": "/back"}, "frontend": {"path": "/front"}}},
        "CooperaAgro": {"repositories": {"coop": {"path": "/coop"}}},
        "clean-software-consulting": {"repositories": {"fundamental": {"path": "/fundamental"}}},
        "alpha": {"repositories": {"a": {"path": "/a"}}},
        "ALPHA": {"repositories": {"b": {"path": "/b"}}},
    }
    path.write_text(yaml.safe_dump({"tabs": groups}, sort_keys=False), encoding="utf-8")
    config = load_config(path)
    tabs = repository_tabs(config)
    assert list(tabs.items()) == [
        ("alpha", ["a"]),
        ("ALPHA", ["b"]),
        ("clean-software-consulting", ["fundamental"]),
        ("CooperaAgro", ["coop"]),
        ("UTFome", ["backend", "frontend"]),
    ]
    assert list(config["tabs"]) == list(groups)
    assert list(config["repositories"]) == ["backend", "frontend", "coop", "fundamental", "a", "b"]
    assert resolve_tab(tabs, None) == "alpha"
    assert resolve_tab(tabs, "unknown") == "alpha"
    assert resolve_tab(tabs, "UTFome") == "UTFome"
    assert resolve_tab(tabs, "ALPHA") == "ALPHA"


@pytest.mark.parametrize(
    "invalid",
    [
        {"tabs": {}},
        {"tabs": []},
        {"tabs": {"": {"repositories": {"x": {"path": "/x"}}}}},
        {"tabs": {"A": {"repositories": {}}}},
        {"tabs": {"A": {"repositories": {"x": {"path": "/x"}}}}, "repositories": {}},
        {"tabs": {"A": {"repositories": {"x": {"path": "/x"}}}, "B": {"repositories": {"x": {"path": "/y"}}}}},
        {"tabs": {"A": {"repositories": {"x": {"url": "ext::bad"}}}}},
    ],
)
def test_invalid_tab_definitions_rejected(tmp_path: Path, invalid: dict) -> None:
    """Ambiguous, empty and unsafe tab definitions fail validation."""
    path = tmp_path / "settings.yaml"
    path.write_text(yaml.safe_dump(invalid), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_switch_tab_resets_only_scope_and_handles_deselection() -> None:
    """Selecting a new tab resets incompatible filters without losing the current section."""
    tabs = {"A": ["a"], "B": ["b"]}
    state = {
        "tab_selector": "B",
        "repository_filter": ["a"],
        "contributor_filter": ["Alice"],
        "human_filter": False,
        "date_range_filter": (1, 2),
        "page_selector": "Data Explorer",
    }
    params = {
        "tab": "A",
        "repo": ["a"],
        "repos": "selected",
        "contributor": ["Alice"],
        "humans": "0",
        "start": "2024-01-01",
        "end": "2024-02-01",
        "page": "Data Explorer",
    }
    switch_tab(tabs, state, params)
    assert state["tab_selector"] == "B" and state["page_selector"] == "Data Explorer"
    assert state["tab_generation"] == 1
    assert params == {"tab": "B", "page": "Data Explorer"}
    state.update(tab_selector=None, repository_filter=["b"])
    params["repo"] = ["b"]
    switch_tab(tabs, state, params)
    assert state["tab_selector"] == "B" and state["repository_filter"] == ["b"]
    assert params["repo"] == ["b"] and state["tab_generation"] == 1


@pytest.fixture
def cached_frames():
    """Build three repository histories with shared SHAs and distinct contributors/LoC."""
    names = ["front", "back", "other", "removed"]
    commits = pd.DataFrame(
        {
            "repo": names,
            "sha": ["shared", "second", "shared", "old"],
            "contributor": ["Alice", "Bob", "Carol", "Removed"],
            "author_date": pd.to_datetime(["2025-01-01", "2025-01-02", "2026-02-01", "2020-01-01"], utc=True),
            "is_merge": False,
            "additions": [1, 2, 30, 40],
            "deletions": 0,
        }
    )
    files = commits[["repo", "sha"]].assign(path=["a.py", "b.py", "c.py", "d.py"])
    loc = files[["repo", "path"]].assign(physical_loc=[10, 20, 300, 400], language="Python")
    metadata = [{"name": name, "path": f"/private/{name}"} for name in names]
    return commits, files, loc, metadata


def test_tab_data_and_file_filters_do_not_leak(cached_frames) -> None:
    """All data sources and repo/SHA pairs remain inside the selected tab."""
    commits, files, loc, metadata = scope_data(*cached_frames, ["front", "back"])
    assert commits.contributor.tolist() == ["Alice", "Bob"]
    assert files.path.tolist() == ["a.py", "b.py"] and loc.physical_loc.sum() == 30
    assert [item["name"] for item in metadata] == ["front", "back"]
    assert matching_file_changes(cached_frames[1], commits).path.tolist() == ["a.py", "b.py"]
    empty = scope_data(*cached_frames, ["missing"])
    assert all(frame.empty for frame in empty[:3]) and empty[3] == []


def test_cli_exports_per_tab(tab_config, cached_frames, tmp_path, monkeypatch) -> None:
    """CLI exports isolate reports even when two tab names normalize to the same slug."""
    monkeypatch.setattr(main, "ROOT", tmp_path)
    save_data(tmp_path / "data" / "processed", *cached_frames)
    main.export(argparse.Namespace(config=str(tab_config), display_name="Analytics"))
    config = load_config(tab_config)
    a = tab_export_dir(tmp_path, config, "Group A")
    b = tab_export_dir(tmp_path, config, "Group-A")
    assert a != b and a.parent == b.parent == tmp_path / "exports" / "tabs"
    for directory, expected, loc in [(a, {"front", "back"}, 30), (b, {"other"}, 300)]:
        for name in ("commit_history", "file_changes", "current_loc"):
            assert set(pd.read_csv(directory / "csv" / f"{name}.csv").repo) == expected
            assert {row["repo"] for row in json.loads((directory / "json" / f"{name}.json").read_text())} == expected
        report = json.loads((directory / "json" / "analysis_metadata.json").read_text())
        assert report["summary"]["loc"] == loc
        assert {row["name"] for row in report["repositories"]} == expected
        assert all("path" not in row for row in report["repositories"])
        assert (directory / "reports" / "analytics-executive-summary.html").is_file()
    assert tab_export_dir(tmp_path, config, "../../escape").parent == a.parent
    assert tab_export_dir(tmp_path, {}, "All repositories") == tmp_path / "exports"


def test_cli_analyzes_all_tabs_and_retains_partial_cache(tmp_path, monkeypatch) -> None:
    """Real local Git sources are analyzed once and partial analysis retains other tabs."""
    import subprocess

    from contribution_analytics.git import load_data

    def create_repo(name, author, contents):
        """Make a committed local repository without network or credentials."""
        repo = tmp_path / name
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", author], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", f"{name}@example.invalid"], check=True)
        (repo / "code.py").write_text(contents, encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "code.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "feat: initial"], check=True)
        return repo

    first = create_repo("first", "First Person", "one\n")
    second = create_repo("second", "Second Person", "one\ntwo\n")
    path = tmp_path / "settings.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "tabs": {
                    "First": {"repositories": {"first": {"path": str(first)}}},
                    "Second": {"repositories": {"second": {"path": str(second)}}},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(main, "ROOT", tmp_path)
    args = argparse.Namespace(config=str(path), repo="all", display_name="Analytics")
    main.analyze(args)
    args.repo = "first"
    main.analyze(args)
    frames = load_data(tmp_path / "data" / "processed")
    assert set(frames[0].repo) == {"first", "second"}
    for tab, repositories in repository_tabs(load_config(path)).items():
        commits, files, loc, metadata = scope_data(*frames, repositories)
        assert len(commits) == 1 and len(files) == 1 and len(metadata) == 1
        assert commits.iloc[0].contributor == f"{tab} Person"
        assert loc.physical_loc.sum() == (1 if tab == "First" else 2)
    main.export(args)


def test_empty_file_and_loc_cache_retains_columns(tmp_path, monkeypatch) -> None:
    """A tab with only empty commits has readable CSV headers and can be exported."""
    import subprocess

    from contribution_analytics.git import load_data

    repo = tmp_path / "empty-files"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Tester",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "empty commit",
        ],
        check=True,
    )
    path = tmp_path / "settings.yaml"
    path.write_text(
        yaml.safe_dump({"tabs": {"Empty": {"repositories": {"empty": {"path": str(repo)}}}}}), encoding="utf-8"
    )
    monkeypatch.setattr(main, "ROOT", tmp_path)
    args = argparse.Namespace(config=str(path), repo="all", display_name="Analytics")
    main.analyze(args)
    commits, files, loc, metadata = load_data(tmp_path / "data" / "processed")
    assert len(commits) == 1 and files.empty and loc.empty and len(metadata) == 1
    assert "repo" in files.columns and "repo" in loc.columns
    main.export(args)
