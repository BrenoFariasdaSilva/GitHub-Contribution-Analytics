"""Configuration-state and copyable YAML tests for optional metrics."""

from itertools import product

import yaml

from contribution_analytics.feature_status import (
    DEFAULTS,
    FEATURE_REQUIREMENTS,
    feature_status,
    missing_settings,
    settings_yaml,
)


def test_default_feature_status():
    """Missing settings use collector defaults and ownership is not implemented."""
    rows = {row["feature"]: row for row in feature_status({})}
    assert rows["GitHub issues and pull requests"]["configuration"] == "Enabled"
    assert rows["Code ownership"]["configuration"] == "Not implemented"
    assert rows["PR size versus line rework"]["missing_settings"] == "github_deep_enabled: true\nrework_enabled: true"


def test_every_flag_combination():
    """All combinations report only missing prerequisites, as valid top-level YAML."""
    for values in product((False, True), repeat=len(DEFAULTS)):
        config = dict(zip(DEFAULTS, values))
        rows = {row["feature"]: row for row in feature_status(config)}
        for feature, keys in FEATURE_REQUIREMENTS.items():
            expected = tuple(key for key in keys if not config[key])
            assert missing_settings(config, keys) == expected
            assert rows[feature]["configuration"] == ("Disabled" if expected else "Enabled")
            assert (yaml.safe_load(settings_yaml(expected)) or {}) == dict.fromkeys(expected, True)
            assert rows[feature]["missing_settings"] == settings_yaml(expected)


def test_deep_metrics_do_not_require_provenance():
    """Review/bug/release enrichment remains available without line rework."""
    config = {"github_enabled": True, "github_deep_enabled": True, "rework_enabled": False}
    assert not missing_settings(config, FEATURE_REQUIREMENTS["GitHub PR details, reviews, bug issues and releases"])
    assert missing_settings(config, FEATURE_REQUIREMENTS["PR size versus line rework"]) == ("rework_enabled",)
