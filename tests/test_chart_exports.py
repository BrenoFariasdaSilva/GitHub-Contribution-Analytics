"""Verify scoped chart identities and image export dimensions without a browser."""

import plotly.graph_objects as go

from contribution_analytics.charts import (
    chart_has_observations,
    chart_identity,
    figure_bundle_signature,
    png_bytes,
    style_chart,
)


def test_chart_identity_separates_sections_tabs_and_punctuation():
    """Similar chart titles or tab names must not share prepared-download state."""
    keys = {
        chart_identity("A", "Overview", "A/B"),
        chart_identity("A", "Overview", "A-B"),
        chart_identity("B", "Overview", "A/B"),
        chart_identity("A", "Contributors", "A/B"),
    }
    assert len(keys) == 4
    assert chart_identity("A", "Overview", "A/B") == chart_identity("A", "Overview", "A/B")


def test_section_bundle_signature_depends_on_title_content_and_order():
    """An old ZIP cannot be downloaded after the displayed charts change."""
    original = [("A", "digest-1"), ("B", "digest-2")]
    signature = figure_bundle_signature(original)
    assert signature == figure_bundle_signature(list(original))
    assert signature != figure_bundle_signature(original[::-1])
    assert signature != figure_bundle_signature([("A", "digest-3"), original[1]])
    assert signature != figure_bundle_signature([("C", "digest-1"), original[1]])


def test_png_export_preserves_tall_figure_layout_with_resource_bound(monkeypatch):
    """Tall contributor charts retain their configured height up to the renderer limit."""
    calls = []

    def capture(_figure, **kwargs):
        """Record the renderer dimensions without needing a Chrome process."""
        calls.append(kwargs)
        return b"png"

    monkeypatch.setattr(go.Figure, "to_image", capture)
    for height in (None, 2200, 5000):
        figure = go.Figure(go.Bar(x=[1], y=[2]))
        figure.update_layout(height=height)
        assert png_bytes(figure) == b"png"
    assert [call["height"] for call in calls] == [1200, 2200, 3200]
    assert all(call["width"] == 2400 and call["scale"] == 2 for call in calls)


def test_chart_empty_states_preserve_observed_zero_values():
    """Suppress blank charts without treating a measured zero as missing data."""
    for trace in (
        go.Bar(x=["a"], y=[None]),
        go.Scatter(x=[1], y=[None]),
        go.Heatmap(z=[[None]]),
        go.Pie(labels=["a"], values=[0]),
        go.Treemap(labels=["a"], parents=[""], values=[0]),
    ):
        assert not chart_has_observations(go.Figure(trace))
    assert not chart_has_observations(go.Figure())
    for trace in (
        go.Bar(x=["a"], y=[0]),
        go.Bar(x=[0], y=["a"], orientation="h"),
        go.Scatter(x=[1], y=[0]),
        go.Heatmap(z=[[0]]),
        go.Pie(labels=["a"], values=[1]),
        go.Histogram(x=[0]),
    ):
        assert chart_has_observations(go.Figure(trace))


def test_compact_chart_preserves_margins_and_export_aspect_ratio(monkeypatch):
    """Calendar exports retain the compact geometry and normal charts keep their defaults."""
    figure = go.Figure(go.Heatmap(z=[[1]]))
    figure.update_layout(meta={"compact_layout": True}, width=1100, height=245, margin={"t": 74})
    style_chart(figure, "Calendar", "plotly_dark")
    assert figure.layout.margin.t == 74

    def capture(_figure, **kwargs):
        """Return the renderer arguments to test the calculated aspect ratio."""
        return kwargs

    monkeypatch.setattr(go.Figure, "to_image", capture)
    assert png_bytes(figure) == {"format": "png", "width": 2400, "height": 535, "scale": 2}
