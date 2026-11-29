"""Test pr size review latency behavior."""

from test_pr_size_merge_latency import pr_context

from contribution_analytics.pr_size_review_latency import pr_size_review_latency


def test_review_pairs_missing_is_not_zero():
    """Verify review pairs missing is not zero."""
    ctx = pr_context()
    assert pr_size_review_latency(ctx).latency_hours.tolist() == [2, 4, 6]
    rows = ctx.metadata[0]["github_deep"]["pulls"]
    rows[0]["first_review_hours"] = None
    rows[1]["review_state"] = "unavailable"
    assert pr_size_review_latency(ctx).number.tolist() == [3]
