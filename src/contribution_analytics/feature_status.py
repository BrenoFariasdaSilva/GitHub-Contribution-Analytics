"""Shared configuration requirements for optional dashboard metrics."""

from collections.abc import Mapping

FEATURE_REQUIREMENTS = {
    "GitHub issues and pull requests": ("github_enabled",),
    "Line rework, historical LoC, survival and rework hotspots": ("rework_enabled",),
    "GitHub PR details, reviews, bug issues and releases": ("github_enabled", "github_deep_enabled"),
    "GitHub Actions": ("github_enabled", "github_actions_enabled"),
    "Python static code quality": ("code_quality_enabled",),
    "Code ownership": ("ownership_enabled",),
    "PR size versus line rework": ("github_enabled", "github_deep_enabled", "rework_enabled"),
}
DEFAULTS = {
    "github_enabled": True,
    "github_deep_enabled": False,
    "rework_enabled": False,
    "ownership_enabled": False,
    "github_actions_enabled": False,
    "code_quality_enabled": False,
}


def missing_settings(config: Mapping, keys: tuple[str, ...]) -> tuple[str, ...]:
    """Return only disabled prerequisites in their declared order."""
    return tuple(key for key in keys if not config.get(key, DEFAULTS[key]))


def settings_yaml(keys: tuple[str, ...]) -> str:
    """Generate a copyable top-level YAML fragment without unrelated options."""
    return "\n".join(f"{key}: true" for key in keys)


def feature_status(config: Mapping) -> list[dict[str, str]]:
    """Describe configured capabilities, not successful data collection."""
    rows = []
    for feature, keys in FEATURE_REQUIREMENTS.items():
        missing = missing_settings(config, keys)
        rows.append(
            {
                "feature": feature,
                "configuration": "Disabled" if missing else "Enabled",
                "required_settings": settings_yaml(keys),
                "missing_settings": settings_yaml(missing),
            }
        )
    return rows
