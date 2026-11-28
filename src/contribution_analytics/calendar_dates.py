"""Calendar date filtering without object-dtype or all-NaT comparisons."""

from datetime import date

import pandas as pd


def calendar_mask(
    timestamps: pd.Series, timezone: str, start: date | None = None, end: date | None = None
) -> pd.Series:
    """Match inclusive local calendar dates, preserving the index and excluding missing timestamps.

    Keep dates as pandas timestamps rather than using dt.date, which can return a
    datetime64 series instead of Python dates when every observation is NaT.
    Drop timezone information after conversion, before normalization, so even
    local dates with a skipped or repeated midnight can be compared safely.
    """
    local = pd.to_datetime(timestamps, utc=True, format="mixed").dt.tz_convert(timezone)
    days = local.dt.tz_localize(None).dt.normalize()
    mask = days.notna()
    if start is not None:
        mask &= days.ge(pd.Timestamp(start).normalize())
    if end is not None:
        mask &= days.le(pd.Timestamp(end).normalize())
    return mask
