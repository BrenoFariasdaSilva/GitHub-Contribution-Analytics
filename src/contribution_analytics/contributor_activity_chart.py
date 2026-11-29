"""GitHub-inspired four-direction contributor activity visualization."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from contribution_analytics.contributor_activity import CATEGORIES

DIRECTIONS = {"Commits": (-1, 0), "Code review": (0, 1), "Issues": (1, 0), "Pull requests": (0, -1)}


def activity_overview_figure(activity: pd.DataFrame, theme: str) -> go.Figure:
    """Draw a four-axis observed-share chart without inventing missing observations."""
    indexed = activity.set_index("activity")
    dark = theme == "plotly_dark"
    background = "#0e1117" if dark else "#ffffff"
    foreground = "#b1bac4" if dark else "#57606a"
    accent = "#3fb950" if dark else "#1a7f37"
    figure = go.Figure()
    points = []
    for label in CATEGORIES:
        dx, dy = DIRECTIONS[label]
        row = indexed.loc[label]
        count, share, coverage = row["count"], row["observed_share_pct"], row["coverage"]
        known = pd.notna(count)
        fraction = float(share) / 100 if pd.notna(share) else 0.0
        color = accent if known else foreground
        figure.add_shape(
            type="line",
            layer="below",
            x0=0,
            y0=0,
            x1=dx,
            y1=dy,
            line={"color": color, "width": 2, "dash": "solid" if known else "dot"},
        )
        if known:
            points.append((dx * fraction, dy * fraction))
            figure.add_trace(
                go.Scatter(
                    x=[0, dx * fraction],
                    y=[0, dy * fraction],
                    mode="lines+markers",
                    line={"color": accent, "width": 6},
                    marker={"size": [0, 10], "color": "#ffffff", "line": {"color": accent, "width": 3}},
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
        percentage = f"{float(share):.1f}%" if pd.notna(share) else "—" if known else "N/A"
        if coverage == "partial" and known:
            percentage += "*"
        figure.add_annotation(
            x=dx * 1.07,
            y=dy * 1.07,
            text=f"{percentage}<br>{label}",
            showarrow=False,
            xanchor="right" if dx < 0 else "left" if dx > 0 else "center",
            yanchor="bottom" if dy > 0 else "top" if dy < 0 else "middle",
            font={"color": foreground, "size": 14},
            hovertext=f"{int(count):,} observed · {coverage}" if known else f"No measurement · {coverage}",
        )
    # A filled polygon is meaningful only when all four categories were measured completely.
    if len(points) == 4 and indexed.coverage.eq("available").all() and indexed.observed_share_pct.notna().all():
        figure.add_trace(
            go.Scatter(
                x=[point[0] for point in [*points, points[0]]],
                y=[point[1] for point in [*points, points[0]]],
                fill="toself",
                fillcolor="rgba(46,160,67,0.18)",
                line={"color": accent, "width": 1},
                mode="lines",
                hoverinfo="skip",
                showlegend=False,
            )
        )
    figure.update_xaxes(visible=False, range=[-1.65, 1.65], fixedrange=True, constrain="domain")
    figure.update_yaxes(
        visible=False, range=[-1.47, 1.47], scaleanchor="x", scaleratio=1, fixedrange=True, constrain="domain"
    )
    figure.update_layout(
        template=theme,
        width=600,
        height=420,
        margin={"l": 10, "r": 10, "t": 52, "b": 12},
        paper_bgcolor=background,
        plot_bgcolor=background,
        showlegend=False,
        meta={"compact_layout": True},
    )
    return figure
