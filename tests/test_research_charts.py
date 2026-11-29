"""Test research charts behavior."""

import pandas as pd

from contribution_analytics.research_charts import research_figure


def test_paired_pr_scatter_and_process_control_limits():
    """Scatter pairs and line-based control limits are not generic bar charts."""
    paired = pd.DataFrame(
        {"repo": ["r"], "number": [1], "churn": [2], "latency_hours": [3], "paired_n": [1], "spearman_rho": [None]}
    )
    figure = research_figure("pr_size_merge_latency", paired)
    assert figure.data[0].type == "scatter" and figure.data[0].mode == "markers"
    spc = pd.DataFrame(
        {"repo": ["r"], "week": ["2024-01-01"], "churn": [2], "center": [1], "lower_limit": [0], "upper_limit": [3]}
    )
    assert len(research_figure("process_control", spc).data) == 4
    assert research_figure("other", paired) is None
