"""Dashboard composition over existing metric keys; no collection or calculation here."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Dashboard:
    """A collection of existing metric tables and explicit interpretation limits."""

    description: str
    metrics: tuple[str, ...]


DASHBOARDS: dict[str, Dashboard] = {
    'Engineering Knowledge Risk': Dashboard(
        'Current committed ownership and selected historical specialization are different populations. '
        'Bus factor is a line-attribution proxy, not evidence of individual expertise or personnel '
        'risk. ',
        (
            'bus_factor',
            'ownership_fragmentation',
            'ownership_distribution',
            'ownership_files',
            'contributor_specialization',
        ),
    ),
    'Contributor Lifecycle': Dashboard(
        'First-observed onboarding is bounded by the configured Git history scope. Retention is '
        'censored; contribution frequency and concentration are descriptive, not employee performance '
        'scores. ',
        (
            'contributor_lifecycle',
            'contributor_specialization',
            'shared_file_collaboration',
            'engineering_seasonality',
        ),
    ),
}
