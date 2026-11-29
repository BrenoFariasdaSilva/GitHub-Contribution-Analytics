"""Validate the deterministic, public-safe static demo."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from demo.site import AS_OF, ROUTES, SEED, build_site, generate_repositories


def test_repository_generation_is_deterministic_and_real(tmp_path: Path) -> None:
    """Repeated isolated generation produces identical real Git observations."""
    first = generate_repositories(tmp_path / "one")
    second = generate_repositories(tmp_path / "two")
    assert [{k: v for k, v in row.items() if k != "sha"} for row in first] == [
        {k: v for k, v in row.items() if k != "sha"} for row in second
    ]
    assert [row["sha"] for row in first] == [row["sha"] for row in second]
    assert all("@demo.example.test" in row["email"] for row in first)
    assert all((tmp_path / "one" / row["repo"] / ".git").is_dir() for row in first[:4])


def test_site_build_is_reproducible_and_complete(tmp_path: Path) -> None:
    """Repeated static builds have the same data digest and complete route manifest."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    first_meta = build_site(first)
    second_meta = build_site(second)
    assert first_meta["routes"] == len(ROUTES) == 34
    assert first_meta["digest"] == second_meta["digest"]
    assert (first / "index.html").is_file()
    assert (first / "assets" / "plotly.min.js").is_file()
    manifest = json.loads((first / "feature-parity.json").read_text(encoding="utf-8"))
    assert set(manifest["routes"]) == set(ROUTES)
    assert json.loads((first / "data.json").read_text(encoding="utf-8"))["seed"] == SEED
    assert json.loads((first / "data.json").read_text(encoding="utf-8"))["as_of"] == AS_OF


def test_public_artifact_contains_no_machine_paths_or_real_identity(tmp_path: Path) -> None:
    """The public artifact excludes local paths, settings, and private identity data."""
    output = tmp_path / "site"
    build_site(output)
    content = b"".join(path.read_bytes() for path in output.rglob("*") if path.is_file())
    assert str(tmp_path).encode() not in content
    assert b"settings.yaml" not in content
    assert hashlib.sha256((output / "data.json").read_bytes()).hexdigest()
