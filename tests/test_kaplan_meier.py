"""Kaplan–Meier estimator tests with tied censoring."""

from collections import Counter

from contribution_analytics.kaplan_meier import estimate


def test_weighted_risk_sets():
    """Tied censoring occurs after removals at the same age."""
    rows = estimate(Counter({86400: 2, 172800: 1}), Counter({86400: 1, 259200: 2}))
    assert rows[1]["at_risk"] == 6 and abs(rows[1]["survival"] - 2 / 3) < 1e-12
    assert rows[2]["at_risk"] == 3 and abs(rows[2]["survival"] - 4 / 9) < 1e-12
