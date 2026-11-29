"""Exact calendar and weekday/hour grids without histogram binning."""

from datetime import date, timedelta
from math import ceil

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def contribution_calendar(daily: pd.DataFrame, year: int, start: date, end: date) -> go.Figure:
    """Plot one cell per calendar day; mask days outside the selected period or year."""
    first = date(year, 1, 1)
    last = date(year, 12, 31)
    monday = first - timedelta(days=first.weekday())
    weeks = ceil(((last - monday).days + 1) / 7)
    columns = [monday + timedelta(weeks=week) for week in range(weeks)]
    counts = dict(zip(pd.to_datetime(daily.date).dt.date, daily.commits, strict=True))
    cells = [[week + timedelta(days=weekday) for week in columns] for weekday in range(7)]
    values = [
        [int(counts.get(day, 0)) if max(first, start) <= day <= min(last, end) else None for day in row]
        for row in cells
    ]
    labels = [week.isoformat() for week in columns]
    figure = go.Figure(
        go.Heatmap(
            x=labels,
            y=WEEKDAYS,
            z=values,
            customdata=[[day.isoformat() for day in row] for row in cells],
            colorscale="Greens",
            zmin=0,
            xgap=2,
            ygap=2,
            hoverongaps=False,
            hovertemplate="%{customdata}<br>Commits: %{z}<extra></extra>",
            colorbar={"title": "Commits"},
        )
    )
    tick_indices = [0, *[i for i in range(1, weeks) if columns[i].month != columns[i - 1].month]]
    figure.update_xaxes(
        type="category",
        tickmode="array",
        tickvals=[labels[i] for i in tick_indices],
        ticktext=[max(columns[i], first).strftime("%b %d") for i in tick_indices],
        title="Week starting Monday",
    )
    figure.update_yaxes(autorange="reversed")
    figure.update_layout(height=350)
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
