"""Issue lifecycle fixtures distinguish snapshot age from closure duration."""

from datetime import date
from types import SimpleNamespace

from contribution_analytics.lifecycle import issue_lifecycle


def test_issue_lifecycle():
    """A closed issue contributes to duration; open age uses the collection timestamp."""
    records = [
        {
            "number": 1,
            "author": "a",
            "is_bot": False,
            "state": "closed",
            "created_at": "2025-01-01T00:00:00Z",
            "closed_at": "2025-01-03T00:00:00Z",
            "merged_at": None,
        },
        {
            "number": 2,
            "author": "a",
            "is_bot": False,
            "state": "open",
            "created_at": "2025-01-02T00:00:00Z",
            "closed_at": None,
            "merged_at": None,
        },
    ]
    ctx = SimpleNamespace(
        metadata=[
            {
                "name": "r",
                "github": {
                    "fetched_at": "2025-01-05T00:00:00Z",
                    "issues": {"state": "available", "reason": "ok", "records": records},
                },
            }
        ],
        repositories=["r"],
        timezone="UTC",
        humans_only=False,
        start=date(2025, 1, 1),
        end=date(2025, 1, 4),
    )
    row = issue_lifecycle(ctx).iloc[0]
    assert row.resolution_median_hours == 48 and row.open_age_median_hours == 72


def test_pr_review_lifecycle():
    """A failed review collection is not classified as an unreviewed merge."""
    from contribution_analytics.lifecycle import pr_review_lifecycle

    rows = [
        {
            "number": 1,
            "merged_at": "2025-01-02T00:00:00Z",
            "review_state": "unavailable",
            "additions": 1,
            "deletions": 1,
        }
    ]
    ctx = SimpleNamespace(
        metadata=[{"name": "r", "github_deep": {"state": "available", "pulls": rows}}],
        repositories=["r"],
        timezone="UTC",
        humans_only=False,
        start=date(2025, 1, 1),
        end=date(2025, 1, 4),
    )
    result = pr_review_lifecycle(ctx).iloc[0]
    assert result.review_covered == 0 and result.unreviewed_pct is None
