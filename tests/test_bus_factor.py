"""Test bus factor behavior."""

from types import SimpleNamespace

from contribution_analytics.bus_factor import bus_factor


def test_bus_factor_threshold():
    """Verify bus factor threshold."""
    ctx = SimpleNamespace(
        repositories=["r"],
        metadata=[
            {
                "name": "r",
                "ownership": {
                    "state": "partial",
                    "records": [
                        {"contributor": "a", "lines": 4},
                        {"contributor": "b", "lines": 3},
                        {"contributor": "c", "lines": 3},
                    ],
                },
            }
        ],
    )
    row = bus_factor(ctx).iloc[0]
    assert row.bus_factor_50 == 2 and row.attributed_lines == 10
