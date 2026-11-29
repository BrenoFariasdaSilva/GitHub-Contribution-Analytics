"""Test precise coverage behavior."""

from datetime import date

import pandas as pd

from contribution_analytics.research import MetricContext, collection_coverage


def test_independent_deep_coverage():
    """Verify independent deep coverage."""
    frame = pd.DataFrame()
    ctx = MetricContext(
        frame,
        frame,
        frame,
        [
            {
                "name": "r",
                "github_deep": {
                    "coverage": [
                        {"source": "PR details", "state": "available"},
                        {"source": "PR reviews", "state": "unavailable"},
                        {"source": "releases", "state": "partial"},
                    ]
                },
            }
        ],
        ["r"],
        {"timezone": "UTC"},
        date.today(),
        date.today(),
    )
    assert collection_coverage(ctx, "github_deep.details_coverage").state.iloc[0] == "available"
    assert collection_coverage(ctx, "github_deep.review_pairs_coverage").state.iloc[0] == "unavailable"
    assert collection_coverage(ctx, "github_deep.releases_coverage").state.iloc[0] == "partial"
