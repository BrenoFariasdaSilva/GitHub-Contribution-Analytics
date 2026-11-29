"""Dashboard composition over existing metric keys; no collection or calculation here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dashboard:
    """A collection of existing metric tables and explicit interpretation limits."""

    description: str
    metrics: tuple[str, ...]


DASHBOARDS: dict[str, Dashboard] = {}
