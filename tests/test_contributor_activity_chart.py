"""Check the four-axis contributor activity chart and missing observations."""

import pandas as pd
import pytest

from contribution_analytics.contributor_activity_chart import activity_overview_figure


def example_activity(complete=True):
    """Return a measured or unlinked four-category activity composition."""
    counts = [2, 1, 1, 2] if complete else [2, None, None, None]
    shares = [100 / 3, 100 / 6, 100 / 6, 100 / 3] if complete else [100, None, None, None]
    return pd.DataFrame(
        {
            "activity": ["Commits", "Code review", "Issues", "Pull requests"],
            "count": counts,
            "observed_share_pct": shares,
            "coverage": ["available"] * 4 if complete else ["available", "unlinked", "unlinked", "unlinked"],
        }
    )


def test_cross_chart_axes_and_unavailable_values():
    """Render the GitHub-style directions and never fill an incomplete activity polygon."""
    for theme in ("plotly_dark", "plotly_white"):
        figure = activity_overview_figure(example_activity(), theme)
        assert len(figure.layout.shapes) == 4
        assert len(figure.data) == 5 and figure.data[-1].fill == "toself"
        assert figure.data[0].x[-1] == pytest.approx(-2 / 6)
        assert figure.data[1].y[-1] == pytest.approx(1 / 6)
        assert figure.data[2].x[-1] == pytest.approx(1 / 6)
        assert figure.data[3].y[-1] == pytest.approx(-2 / 6)
        assert figure.layout.yaxis.scaleanchor == "x"
    figure = activity_overview_figure(example_activity(False), "plotly_dark")
    assert len(figure.data) == 1 and figure.data[0].fill is None
    assert sum("N/A" in annotation.text for annotation in figure.layout.annotations) == 3


def test_zero_and_partial_activity_have_no_filled_polygon():
    """Measured zeros and partial counts remain visibly distinct from unknown categories."""
    activity = example_activity().assign(count=0, observed_share_pct=None)
    assert len(activity_overview_figure(activity, "plotly_dark").data) == 4
    activity = example_activity()
    activity.loc[0, "coverage"] = "partial"
    figure = activity_overview_figure(activity, "plotly_dark")
    assert len(figure.data) == 4 and "*" in figure.layout.annotations[0].text
