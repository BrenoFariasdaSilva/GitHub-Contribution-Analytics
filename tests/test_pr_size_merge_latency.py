"""Test pr size merge latency behavior."""

from datetime import date
from types import SimpleNamespace

from contribution_analytics.pr_size_merge_latency import pr_size_merge_latency


def pr_context():
    """Build pr context."""
    pulls = [
        {
            "number": i,
            "created_at": "2024-01-01T00:00:00Z",
            "merged_at": f"2024-01-0{i + 1}T00:00:00Z",
            "additions": i,
            "deletions": 0,
            "review_state": "available",
            "first_review_hours": i * 2,
        }
        for i in range(1, 4)
    ]
    return SimpleNamespace(
        repositories=["r"],
        humans_only=False,
        timezone="UTC",
        start=date(2024, 1, 1),
        end=date(2024, 1, 5),
        metadata=[
            {
                "name": "r",
                "github": {
                    "pulls": {"state": "available", "records": [{"number": i, "is_bot": False} for i in range(1, 4)]}
                },
                "github_deep": {"state": "available", "pulls": pulls},
            }
        ],
    )


def test_merge_pairs_and_spearman():
    """Verify merge pairs and spearman."""
    ctx = pr_context()
    result = pr_size_merge_latency(ctx)
    assert result.latency_hours.tolist() == [24, 48, 72]
    assert result.spearman_rho.eq(1).all()
    ctx.metadata[0]["github_deep"]["pulls"][0]["additions"] = None
    assert pr_size_merge_latency(ctx).spearman_rho.isna().all()
