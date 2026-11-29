"""Review latency versus PR size from existing measured review observations."""

import pandas as pd

from contribution_analytics.pr_size_merge_latency import paired_prs


def pr_size_review_latency(ctx) -> pd.DataFrame:
    """Exclude unavailable reviews and PRs without submitted reviews."""
    return paired_prs(ctx, review=True)
