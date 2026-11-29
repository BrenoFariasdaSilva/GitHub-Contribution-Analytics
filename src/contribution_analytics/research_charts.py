"""Metric-specific Plotly charts; pure chart construction without Streamlit dependencies."""

import pandas as pd
import plotly.express as px

from contribution_analytics.calendar_charts import seasonality_figure


def research_figure(key: str, table: pd.DataFrame):
    """Return a chart for special metric types, or None for generic rendering."""
    if table.empty:
        return None
    if key in {"pr_size_merge_latency", "pr_size_review_latency"}:
        return px.scatter(
            table, x="churn", y="latency_hours", color="repo", hover_data=["number", "paired_n", "spearman_rho"]
        )
    if key == "backlog_forecast":
        return px.line(
            table,
            x="forecast_date",
            y="projected_backlog",
            color="repo",
            markers=True,
            hover_data=["baseline_backlog", "weekly_net", "training_weeks"],
        )
    if key == "process_control":
        data = table.melt(
            id_vars=["repo", "week"],
            value_vars=["churn", "center", "lower_limit", "upper_limit"],
            var_name="series",
            value_name="lines",
        )
        return px.line(data, x="week", y="lines", color="series", facet_col="repo", facet_col_wrap=3, markers=False)
    if key == "engineering_seasonality":
        return seasonality_figure(table)
    if key == "contributor_lifecycle":
        return px.line(
            table,
            x="month",
            y="retention_30d_pct",
            color="repo",
            markers=True,
            hover_data=["onboarded", "eligible_30d", "retained_30d"],
        )
    if key == "release_cadence":
        return px.line(table, x="month", y="published_releases", color="repo", markers=True)
    return None
