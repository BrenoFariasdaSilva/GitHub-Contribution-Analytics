"""Test badge payloads against real coverage totals without external services."""

import json

import pytest

from scripts.coverage_badges import badge, write_badges


@pytest.mark.parametrize(("value", "color"), [(100, "brightgreen"), (85.17, "green"), (60, "yellow"), (0, "red")])
def test_badge_thresholds(value, color):
    """Display measured values rather than hard-coded coverage or success claims."""
    assert badge("coverage", value) == {
        "schemaVersion": 1,
        "label": "coverage",
        "message": f"{value:.1f}%",
        "color": color,
    }


@pytest.mark.parametrize("value", [-1, 101, float("nan"), float("inf"), True, "85"])
def test_invalid_badge_values(value):
    """Reject invalid coverage values instead of generating a misleading badge."""
    with pytest.raises(ValueError, match="Coverage must"):
        badge("coverage", value)


def test_badges_use_distinct_coverage_dimensions(tmp_path):
    """Produce independent statement, branch and combined endpoints from one report."""
    report = tmp_path / "report.json"
    output = tmp_path / "badges"
    report.write_text(
        json.dumps(
            {
                "totals": {
                    "num_branches": 20,
                    "num_statements": 80,
                    "percent_covered": 85,
                    "percent_statements_covered": 90,
                    "percent_branches_covered": 65,
                }
            }
        ),
        encoding="utf-8",
    )
    write_badges(report, output)
    assert json.loads((output / "coverage.json").read_text())["message"] == "85.0%"
    assert json.loads((output / "statements.json").read_text())["message"] == "90.0%"
    assert json.loads((output / "branches.json").read_text())["message"] == "65.0%"
    report.write_text('{"totals": {"num_branches": 0, "num_statements": 80}}', encoding="utf-8")
    with pytest.raises(ValueError, match="branch coverage"):
        write_badges(report, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()
