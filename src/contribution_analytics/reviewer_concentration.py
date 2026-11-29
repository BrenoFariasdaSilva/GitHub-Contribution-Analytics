"""Concentration of observed distinct PR-reviewer assignments."""

import pandas as pd

from contribution_analytics.collaboration import review_network


def reviewer_concentration(ctx) -> pd.DataFrame:
    """Reuse the established review identity population, not individual review-event counts."""
    edges = review_network(ctx)
    if edges.empty:
        return pd.DataFrame()
    result = edges.groupby(["repo", "reviewer"], as_index=False).reviewed_prs.sum()
    result["assignments"] = result.groupby("repo").reviewed_prs.transform("sum")
    shares = result.reviewed_prs / result.assignments
    result["share_pct"] = 100 * shares
    result["hhi"] = shares.pow(2).groupby(result.repo).transform("sum")
    return result.sort_values(["repo", "reviewed_prs", "reviewer"], ascending=[True, False, True])
