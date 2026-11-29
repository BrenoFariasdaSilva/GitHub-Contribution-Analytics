"""Reusable Plotly charts for the local dashboard."""

from __future__ import annotations

import hashlib
import json
import re
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def configure_chart_colors(theme: str) -> None:
    """Give Plotly Express real colors before Streamlit can insert browser-only placeholders."""
    px.defaults.template = theme
    px.defaults.color_discrete_sequence = px.colors.qualitative.Plotly
    px.defaults.color_continuous_scale = (
        ["#1d4ed8", "#3b82f6", "#60a5fa", "#a5d8ff"]
        if theme == "plotly_dark"
        else ["#bfdbfe", "#60a5fa", "#2563eb", "#1e3a8a"]
    )


def style_chart(figure: go.Figure, title: str, theme: str) -> go.Figure:
    """Apply the same layout to dashboard and exported figures."""
    compact = isinstance(figure.layout.meta, dict) and figure.layout.meta.get("compact_layout")
    figure.update_layout(title=title, template=theme, legend_title_text="")
    if not compact:
        figure.update_layout(margin={"l": 20, "r": 20, "t": 45, "b": 20})
    return figure


def png_bytes(figure: go.Figure) -> bytes:
    """Render a high-resolution PNG with a bounded height."""
    height = max(1200, min(3200, max(80 * len(figure.data) + 1000, figure.layout.height or 0)))
    if isinstance(figure.layout.meta, dict) and figure.layout.meta.get("compact_layout"):
        # Keep the original font sizes, cell gaps and margins in proportion to the chart.
        width = figure.layout.width or 1200
        scale = 4800 / width
        height = max(1, min(figure.layout.height or 260, int(6400 / scale)))
        return figure.to_image(format="png", width=width, height=height, scale=scale)
    return figure.to_image(format="png", width=2400, height=height, scale=2)


def chart_has_observations(figure: go.Figure) -> bool:
    """Distinguish genuinely empty figures from measured zero values."""
    for trace in figure.data:
        kind = trace.type
        if kind in {"pie", "sunburst", "treemap"}:
            values = pd.to_numeric(pd.Series(trace.values, dtype=object), errors="coerce").to_numpy(dtype=float)
            if np.any(np.isfinite(values) & (values > 0)):
                return True
        elif kind == "heatmap":
            if trace.z is not None and pd.notna(np.asarray(trace.z, dtype=object)).any():
                return True
        elif kind in {"bar", "histogram"}:
            horizontal = trace.orientation == "h"
            use_x = horizontal if kind == "bar" else not horizontal
            values = trace.x if use_x else trace.y
            if values is not None and pd.notna(np.asarray(values, dtype=object)).any():
                return True
        elif kind in {"scatter", "scattergl"}:
            if (
                trace.x is not None
                and trace.y is not None
                and any(pd.notna(x) and pd.notna(y) for x, y in zip(trace.x, trace.y, strict=False))
            ):
                return True
        else:
            # Preserve unfamiliar trace types rather than hiding them speculatively.
            return True
    return False


def chart_identity(tab: str, section: str, title: str) -> str:
    """Identify a chart by its full scope, without collisions from filename normalization."""
    return hashlib.sha256(json.dumps([tab, section, title], ensure_ascii=False).encode()).hexdigest()


def figure_bundle_signature(figures: list[tuple[str, str]]) -> str:
    """Fingerprint the exact ordered titles and serialized chart contents in a bundle."""
    return hashlib.sha256(json.dumps(figures, ensure_ascii=False).encode()).hexdigest()


def figures_zip(figures: list[tuple[str, go.Figure]], slug: str) -> bytes:
    """Package figures using the same renderer as individual downloads."""
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for index, (title, figure) in enumerate(figures, start=1):
            filename = f"{slug}-{index:02d}-{re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')}.png"
            archive.writestr(filename, png_bytes(figure))
    return output.getvalue()


def contributor_rank_bar(ranking: pd.DataFrame, color: str) -> go.Figure:
    """Keep every contributor label visible in a descending horizontal ranking."""
    ordered = ranking.iloc[::-1]
    figure = px.bar(ordered, x="commits", y="contributor", orientation="h", color=color, text="commits")
    figure.update_layout(height=max(500, 32 * len(ordered) + 140))
    figure.update_yaxes(tickmode="array", tickvals=ordered.contributor.tolist(), automargin=True)
    return figure
