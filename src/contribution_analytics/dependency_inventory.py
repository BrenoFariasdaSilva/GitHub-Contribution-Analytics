"""Manifest path evidence only; does not infer installed packages or vulnerabilities."""

from pathlib import PurePosixPath

import pandas as pd

MANIFESTS = {
    "pyproject.toml": "Python",
    "setup.py": "Python",
    "setup.cfg": "Python",
    "pipfile": "Python",
    "package.json": "JavaScript",
    "pom.xml": "JVM",
    "build.gradle": "JVM",
    "build.gradle.kts": "JVM",
    "cargo.toml": "Rust",
    "go.mod": "Go",
    "gemfile": "Ruby",
    "composer.json": "PHP",
    "mix.exs": "Elixir",
    "pubspec.yaml": "Dart",
    "packages.config": ".NET",
    "directory.packages.props": ".NET",
}
LOCKS = {
    "package-lock.json": "JavaScript",
    "yarn.lock": "JavaScript",
    "pnpm-lock.yaml": "JavaScript",
    "bun.lock": "JavaScript",
    "bun.lockb": "JavaScript",
    "poetry.lock": "Python",
    "uv.lock": "Python",
    "pipfile.lock": "Python",
    "cargo.lock": "Rust",
    "go.sum": "Go",
    "gemfile.lock": "Ruby",
    "composer.lock": "PHP",
    "mix.lock": "Elixir",
    "pubspec.lock": "Dart",
    "packages.lock.json": ".NET",
}


def classify_manifest(path: str) -> tuple[str, str] | None:
    """Recognize common filenames without inspecting or exporting manifest contents."""
    name = PurePosixPath(path).name.lower()
    if name in LOCKS:
        return LOCKS[name], "lockfile"
    if name in MANIFESTS:
        return MANIFESTS[name], "manifest"
    if name.startswith("requirements") and name.endswith(".txt"):
        return "Python", "manifest"
    if name.endswith((".csproj", ".fsproj", ".vbproj")):
        return ".NET", "manifest"
    return None


def dependency_inventory(ctx) -> pd.DataFrame:
    """List only recognized paths in current readable LoC scope."""
    if ctx.loc.empty or not {"repo", "path"}.issubset(ctx.loc):
        return pd.DataFrame()
    rows = []
    for repo, path in ctx.loc[["repo", "path"]].drop_duplicates().itertuples(index=False, name=None):
        evidence = classify_manifest(path)
        if evidence is not None:
            ecosystem, kind = evidence
            rows.append({"repo": repo, "path": path, "ecosystem": ecosystem, "kind": kind})
    return pd.DataFrame(rows)
