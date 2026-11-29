"""Exact calendar and weekday/hour grids without histogram binning."""

from datetime import date, timedelta
from math import ceil

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

CALENDAR_COLORS = {
    "plotly_dark": ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"),
    "plotly_white": ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
}


def calendar_scale(maximum: int, theme: str) -> tuple[list, list[str]]:
    """Map exact counts to four positive intensity bands and a separate zero color."""
    colors = CALENDAR_COLORS[theme]
    top = max(4, maximum)
    limits = [ceil(top * i / 4) for i in range(5)]
    edges = [0.0, *((limit + 0.5) / top for limit in limits[:-1]), 1.0]
    scale = [[edge, color] for i, color in enumerate(colors) for edge in edges[i : i + 2]]
    bands = ["0"] + [f"{low + 1}–{high}" for low, high in zip(limits[:-1], limits[1:], strict=True)]
    return scale, bands


def contribution_calendar(
    daily: pd.DataFrame, year: int, start: date, end: date, theme: str = "plotly_dark"
) -> go.Figure:
    """Render a compact GitHub-style calendar while preserving exact dates and counts."""
    first = date(year, 1, 1)
    last = date(year, 12, 31)
    monday = first - timedelta(days=first.weekday())
    weeks = ceil(((last - monday).days + 1) / 7)
    columns = [monday + timedelta(weeks=week) for week in range(weeks)]
    counts = daily.assign(date=pd.to_datetime(daily.date).dt.date).groupby("date").commits.sum().to_dict()
    cells = [[week + timedelta(days=weekday) for week in columns] for weekday in range(7)]
    values = [
        [int(counts.get(day, 0)) if max(first, start) <= day <= min(last, end) else None for day in row]
        for row in cells
    ]
    maximum = max((value for row in values for value in row if value is not None), default=0)
    scale, bands = calendar_scale(maximum, theme)
    figure = go.Figure(
        go.Heatmap(
            x=list(range(weeks)),
            y=list(range(7)),
            z=values,
            customdata=[[day.isoformat() for day in row] for row in cells],
            colorscale=scale,
            zmin=0,
            zmax=max(4, maximum),
            xgap=3,
            ygap=3,
            showscale=False,
            hoverongaps=False,
            hovertemplate="%{customdata}<br>Authored commits: %{z}<extra></extra>",
        )
    )
    month_positions = [(date(year, month, 1) - monday).days // 7 for month in range(1, 13)]
    figure.update_xaxes(
        range=[-0.5, weeks - 0.5],
        tickmode="array",
        tickvals=month_positions,
        ticktext=[date(year, month, 1).strftime("%b") for month in range(1, 13)],
        side="top",
        ticks="",
        showgrid=False,
        zeroline=False,
        fixedrange=True,
        constrain="domain",
    )
    figure.update_yaxes(
        range=[6.5, -0.5],
        tickmode="array",
        tickvals=[0, 2, 4, 6],
        ticktext=["Mon", "Wed", "Fri", "Sun"],
        ticks="",
        showgrid=False,
        zeroline=False,
        fixedrange=True,
        scaleanchor="x",
        scaleratio=1,
        constrain="domain",
    )
    background = "#0e1117" if theme == "plotly_dark" else "#ffffff"
    foreground = "#b1bac4" if theme == "plotly_dark" else "#57606a"
    figure.update_layout(
        template=theme,
        width=1200,
        height=260,
        margin={"l": 48, "r": 20, "t": 74, "b": 42},
        paper_bgcolor=background,
        plot_bgcolor=background,
        font={"color": foreground, "size": 12},
        meta={"compact_layout": True},
        annotations=[
            {
                "xref": "paper",
                "yref": "paper",
                "x": 0,
                "y": -0.23,
                "text": "Blank = outside selected dates",
                "showarrow": False,
                "xanchor": "left",
                "font": {"size": 11},
            },
            {
                "xref": "paper",
                "yref": "paper",
                "x": 1,
                "y": -0.23,
                "text": "Less &nbsp;"
                + " ".join(f'<span style="color:{color};font-size:17px">■</span>' for color in CALENDAR_COLORS[theme])
                + "&nbsp; More",
                "showarrow": False,
                "xanchor": "right",
                "font": {"size": 13},
                "hovertext": "Commit counts: " + ", ".join(bands),
            },
        ],
    )
    return figure


def weekday_hour_grid(table: pd.DataFrame) -> list[list[int]]:
    """Return a complete Monday-to-Sunday by 24-hour commit-count matrix."""
    totals = table.groupby(["weekday", "hour"])["commits"].sum()
    return [[int(totals.get((day, hour), 0)) for hour in range(24)] for day in range(7)]


def weekday_hour_trace(table: pd.DataFrame, **kwargs) -> go.Heatmap:
    """Construct exact hourly cells with readable weekdays and counts."""
    return go.Heatmap(
        x=list(range(24)),
        y=WEEKDAYS,
        z=weekday_hour_grid(table),
        hovertemplate="%{y}, %{x}:00<br>Commits: %{z}<extra></extra>",
        **kwargs,
    )


def commit_timing_figure(table: pd.DataFrame) -> go.Figure:
    """Render the existing named-weekday timing table as a precise heatmap."""
    numeric = table.assign(weekday=table.weekday.map({day: index for index, day in enumerate(WEEKDAYS)}))
    figure = go.Figure(weekday_hour_trace(numeric, colorscale="Blues", zmin=0, colorbar={"title": "Commits"}))
    figure.update_xaxes(dtick=1, title="Hour (local time)")
    figure.update_yaxes(autorange="reversed")
    return figure


def seasonality_figure(table: pd.DataFrame) -> go.Figure:
    """Render a separate exact hourly matrix per repository on a shared color scale."""
    repositories = sorted(table.repo.unique())
    columns = min(3, len(repositories))
    rows = ceil(len(repositories) / columns)
    figure = make_subplots(rows=rows, cols=columns, subplot_titles=repositories)
    for index, repo in enumerate(repositories):
        figure.add_trace(
            weekday_hour_trace(table[table.repo == repo], coloraxis="coloraxis"),
            row=index // columns + 1,
            col=index % columns + 1,
        )
    figure.update_xaxes(dtick=3, title="Hour (local time)")
    figure.update_yaxes(autorange="reversed")
    figure.update_layout(
        coloraxis={"colorscale": "Blues", "cmin": 0, "colorbar": {"title": "Commits"}}, height=350 * rows
    )
    return figure
