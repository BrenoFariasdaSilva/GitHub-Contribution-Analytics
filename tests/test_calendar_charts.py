"""Check exact calendar cells and local-hour chart aggregation."""

from datetime import date

import pandas as pd

from contribution_analytics.calendar_charts import commit_timing_figure, contribution_calendar, seasonality_figure


def test_calendar_keeps_iso_week_year_boundaries_distinct():
    """January and December Mondays with the same ISO week remain distinct cells."""
    daily = pd.DataFrame({"date": [date(2018, 1, 1), date(2018, 12, 31)], "commits": [2, 3]})
    trace = contribution_calendar(daily, 2018, date(2018, 1, 1), date(2018, 12, 31)).data[0]
    assert len(trace.x) == 53 and len(trace.y) == 7
    assert trace.z[0][0] == 2 and trace.z[0][-1] == 3
    assert trace.z[1][0] == 0 and trace.z[1][-1] is None
    assert trace.customdata[0][-1] == "2018-12-31"
    assert sum(value for row in trace.z for value in row if value is not None) == 5


def test_calendar_masks_unselected_dates_and_keeps_leap_day():
    """A restricted leap-year window distinguishes zero activity from dates outside scope."""
    daily = pd.DataFrame({"date": [date(2024, 2, 29)], "commits": [7]})
    trace = contribution_calendar(daily, 2024, date(2024, 2, 28), date(2024, 3, 1)).data[0]
    observed = {
        day: value
        for dates, values in zip(trace.customdata, trace.z, strict=True)
        for day, value in zip(dates, values, strict=True)
        if value is not None
    }
    assert observed == {"2024-02-28": 0, "2024-02-29": 7, "2024-03-01": 0}


def test_hourly_heatmaps_do_not_merge_bins_or_repositories():
    """Every hour and weekday has its own cell, including absent observations."""
    timing = pd.DataFrame({"weekday": ["Monday", "Sunday"], "hour": [0, 23], "commits": [2, 5]})
    trace = commit_timing_figure(timing).data[0]
    assert len(trace.x) == 24 and trace.z[0][0] == 2 and trace.z[6][23] == 5
    assert trace.z[0][1] == 0
    table = pd.DataFrame({"repo": ["a", "b", "b"], "weekday": [0, 0, 6], "hour": [0, 0, 23], "commits": [2, 3, 5]})
    figure = seasonality_figure(table)
    assert len(figure.data) == 2
    assert figure.data[0].z[0][0] == 2
    assert figure.data[1].z[0][0] == 3 and figure.data[1].z[6][23] == 5


def test_calendar_github_palette_and_compact_geometry():
    """Both themes use five discrete levels, month labels and square-cell geometry."""
    daily = pd.DataFrame({"date": [date(2024, 1, 1), date(2024, 12, 31)], "commits": [1, 5]})
    for theme, zero, highest in (("plotly_dark", "#161b22", "#39d353"), ("plotly_white", "#ebedf0", "#216e39")):
        fig = contribution_calendar(daily, 2024, date(2024, 1, 1), date(2024, 12, 31), theme)
        trace = fig.data[0]
        assert trace.colorscale[0] == (0, zero)
        assert trace.colorscale[-1] == (1, highest)
        assert trace.zmax == 5 and not trace.showscale
        assert trace.xgap == trace.ygap == 3
        assert fig.layout.yaxis.scaleanchor == "x" and fig.layout.yaxis.scaleratio == 1
        assert fig.layout.xaxis.side == "top"
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        assert list(fig.layout.xaxis.ticktext) == months
        assert fig.layout.height < 300
        assert sum(value is not None for row in trace.z for value in row) == 366
        assert sum(value or 0 for row in trace.z for value in row) == 6


def test_calendar_duplicate_days_and_zero_activity():
    """Repeated daily rows are summed and an entirely inactive period remains measurable."""
    day = date(2024, 2, 29)
    daily = pd.DataFrame({"date": [day, day], "commits": [2, 3]})
    for table, total in ((daily, 5), (daily.iloc[:0], 0)):
        trace = contribution_calendar(table, 2024, day, day).data[0]
        assert sum(value or 0 for row in trace.z for value in row) == total
        assert sum(value is not None for row in trace.z for value in row) == 1
        assert trace.zmax >= 4
