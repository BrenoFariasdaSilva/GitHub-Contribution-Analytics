"""Conservative, configurable path classification without source-content inspection."""

from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import PurePosixPath

SOURCE_SUFFIXES = frozenset(
    {
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".mjs",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".cc",
        ".java",
        ".kt",
        ".go",
        ".rs",
        ".rb",
        ".php",
        ".cs",
        ".swift",
        ".scala",
        ".sql",
        ".sh",
        ".bash",
        ".ps1",
        ".css",
        ".scss",
        ".html",
        ".vue",
        ".svelte",
        ".r",
        ".lua",
    }
)
GENERATED_PATTERNS = (
    "*.min.js",
    "*.min.css",
    "*.generated.*",
    "*_pb2.py",
    "*.lock",
    "package-lock.json",
    "*/generated/*",
    "generated/*",
    "*/vendor/*",
    "vendor/*",
)


def classify_path(path: str, patterns=()) -> str:
    """Classify a Git POSIX path; generated rules take precedence over test/source rules."""
    parts = PurePosixPath(path).parts
    name = parts[-1].lower() if parts else ""
    suffix = PurePosixPath(name).suffix
    normalized = path.lower()
    if any(
        fnmatchcase(normalized, pattern.lower()) or fnmatchcase(name, pattern.lower())
        for pattern in (*GENERATED_PATTERNS, *patterns)
    ):
        return "generated"
    if suffix in SOURCE_SUFFIXES:
        if any(part.lower() in {"test", "tests", "spec", "specs", "__tests__"} for part in parts[:-1]) or (
            name.startswith("test_") or ".test." in name or ".spec." in name or name.endswith("_test.py")
        ):
            return "test"
        return "source"
    if suffix in {".md", ".rst", ".adoc", ".txt"}:
        return "documentation"
    if suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".xml"}:
        return "configuration"
    return "other"


def classification_signature(config: dict) -> list:
    """Return stable settings for checking cache compatibility."""
    return [
        config.get("file_scope", "all"),
        sorted(config.get("generated_patterns", [])),
        sorted(config.get("exclude_dirs", [])),
        sorted(config.get("exclude_files", [])),
    ]


def classified_loc(ctx):
    """Summarize current classified physical lines and file counts by repository and category."""
    if "file_category" not in ctx.loc:
        return ctx.loc.iloc[:0]
    return ctx.loc.groupby(["repo", "file_category"], as_index=False).agg(
        files=("path", "nunique"), physical_loc=("physical_loc", "sum")
    )
