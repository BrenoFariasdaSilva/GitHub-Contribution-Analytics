"""Tests for safe configuration loading."""

import tomllib
from pathlib import Path

import pytest

from contribution_analytics.config import config_path, load_config


def test_config_path_prefers_explicit_value(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An explicit CLI path wins over the environment setting."""
    monkeypatch.setenv("CONTRIBUTION_ANALYTICS_CONFIG", "environment.yaml")
    assert config_path("explicit.yaml", tmp_path) == Path("explicit.yaml")


def test_load_config_adds_safe_defaults(tmp_path: Path) -> None:
    """A minimal valid configuration receives non-sensitive defaults."""
    path = tmp_path / "settings.yaml"
    path.write_text("repositories:\n  sample:\n    path: /tmp/sample\n", encoding="utf-8")
    assert load_config(path)["timezone"] == "America/Sao_Paulo"


def test_load_config_rejects_missing_repository_paths(tmp_path: Path) -> None:
    """Repository entries require exactly one explicit source."""
    path = tmp_path / "settings.yaml"
    path.write_text("repositories:\n  sample: {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly one of path or url"):
        load_config(path)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/OWNER/backend.git",
        "https://github.com/OWNER/backend",
        "git@github.com:OWNER/backend.git",
        "ssh://git@example.org/owner/repo.git",
        "file:///tmp/test-remote.git",
    ],
)
def test_load_config_accepts_remote_urls(tmp_path: Path, url: str) -> None:
    """Common HTTPS, SSH, and local test remotes are accepted."""
    path = tmp_path / "settings.yaml"
    path.write_text(f"repositories:\n  backend:\n    url: {url}\n    github: OWNER/backend\n", encoding="utf-8")
    assert load_config(path)["repositories"]["backend"] == {"url": url, "github": "OWNER/backend"}


def test_load_config_accepts_mixed_sources(tmp_path: Path) -> None:
    """Local and URL repositories coexist without changing existing options."""
    path = tmp_path / "settings.yaml"
    path.write_text(
        "repositories:\n  local:\n    path: /tmp/local\n  remote:\n    url: https://example.org/team/repo.git\n"
        "github_enabled: false\nownership_enabled: true\n",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config["repositories"]["local"]["path"] == "/tmp/local"
    assert config["repositories"]["remote"]["url"].endswith("repo.git")
    assert config["github_enabled"] is False and config["ownership_enabled"] is True


@pytest.mark.parametrize(
    "source",
    [
        "    path: /tmp/local\n    url: https://example.org/repo.git",
        "    path: ''\n    url: https://example.org/repo.git",
        "    path: ''",
        "    url: ext::ssh example.org",
        "    url: https://user:secret@example.org/repo.git",
        "    url: https://example.org/../repo.git",
        "    url: git@github.com:--upload-pack=evil",
        "    url: https://example.org/repo.git?token=secret",
    ],
)
def test_load_config_rejects_ambiguous_or_unsafe_sources(tmp_path: Path, source: str) -> None:
    """Configuration rejects multiple sources, credentials, and unsafe Git transports."""
    path = tmp_path / "settings.yaml"
    path.write_text(f"repositories:\n  sample:\n{source}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sample"):
        load_config(path)


def test_load_config_rejects_invalid_timezone(tmp_path: Path) -> None:
    """Timezone values are validated before analytics begins."""
    path = tmp_path / "settings.yaml"
    path.write_text("repositories:\n  sample:\n    path: /tmp/sample\ntimezone: nowhere/invalid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid timezone"):
        load_config(path)


def test_load_config_rejects_non_mapping(tmp_path: Path) -> None:
    """Malformed YAML root values receive a clear validation error."""
    path = tmp_path / "settings.yaml"
    path.write_text("- repository\n", encoding="utf-8")
    with pytest.raises(ValueError, match="YAML mapping"):
        load_config(path)


def test_local_dashboard_disables_usage_telemetry() -> None:
    """The local-first browser must not send Streamlit usage events."""
    settings = tomllib.loads((Path(__file__).resolve().parents[1] / ".streamlit" / "config.toml").read_text())
    assert settings["browser"]["gatherUsageStats"] is False


def test_config_path_defaults_to_project_root(monkeypatch, tmp_path: Path) -> None:
    """The root settings file is the default; an environment override still wins."""
    monkeypatch.delenv("CONTRIBUTION_ANALYTICS_CONFIG", raising=False)
    assert config_path(None, tmp_path) == tmp_path / "settings.yaml"
    monkeypatch.setenv("CONTRIBUTION_ANALYTICS_CONFIG", "alternate.yaml")
    assert config_path(None, tmp_path) == Path("alternate.yaml")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("github_enabled", "'true'"),
        ("rework_enabled", "1"),
        ("github_deep_enabled", "null"),
        ("history_scope", "invalid"),
        ("file_scope", "invalid"),
        ("generated_patterns", "[123]"),
        ("ownership_enabled", "'false'"),
        ("github_actions_enabled", "'false'"),
        ("code_quality_enabled", "'false'"),
        ("github_workers", "5"),
        ("github_pr_cache_hours", "721"),
        ("github_transport", "invalid"),
        ("github_graphql_batch_size", "26"),
        ("github_actions_incremental_enabled", "'false'"),
        ("github_actions_cache_minutes", "61"),
        ("github_full_reconcile_hours", "0"),
        ("github_snapshot_cache_minutes", "true"),
        ("github_incremental_enabled", "'false'"),
        ("github_conditional_requests", "'false'"),
        ("github_global_max_concurrency", "0"),
        ("repository_workers", "9"),
        ("startup_mode", "invalid"),
        ("incremental_exports", "'false'"),
        ("png_on_demand", "'false'"),
        ("performance_history_enabled", "'false'"),
    ],
)
def test_invalid_collector_settings_fail_before_collection(tmp_path, key, value):
    """Reject invalid feature flags and performance limits, including booleans as integers."""
    path = tmp_path / "settings.yaml"
    path.write_text(f"repositories:\n  sample:\n    path: /tmp/sample\n{key}: {value}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=key):
        load_config(path)


@pytest.mark.parametrize("minutes", [0, 60])
def test_snapshot_cache_minute_boundaries(tmp_path, minutes):
    """Accept both documented bounds without coercing or changing a configured TTL."""
    path = tmp_path / "settings.yaml"
    path.write_text(
        f"repositories:\n  sample:\n    path: /tmp/sample\ngithub_snapshot_cache_minutes: {minutes}\n"
        f"github_actions_cache_minutes: {minutes}\n",
        encoding="utf-8",
    )
    config = load_config(path)
    assert config["github_snapshot_cache_minutes"] == minutes
    assert config["github_actions_cache_minutes"] == minutes


@pytest.mark.parametrize("value", ["[]", "{Ada: ada}", "{Ada: [123]}", "{Ada: ['invalid login']}"])
def test_invalid_contributor_login_mapping(tmp_path, value):
    """Reject malformed optional identity mappings before rendering a profile."""
    path = tmp_path / "settings.yaml"
    path.write_text(
        f"repositories:\n  sample:\n    path: /tmp/sample\ngithub_contributor_logins: {value}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="github_contributor_logins"):
        load_config(path)


def test_contributor_login_mapping_is_optional_and_explicit(tmp_path):
    """Keep existing settings compatible and accept explicit account aliases."""
    path = tmp_path / "settings.yaml"
    base = "repositories:\n  sample:\n    path: /tmp/sample\n"
    path.write_text(base, encoding="utf-8")
    assert load_config(path)["github_contributor_logins"] == {}
    path.write_text(base + "github_contributor_logins: {Ada: [Ada-Dev, ada-alt]}\n", encoding="utf-8")
    assert load_config(path)["github_contributor_logins"] == {"Ada": ["Ada-Dev", "ada-alt"]}
