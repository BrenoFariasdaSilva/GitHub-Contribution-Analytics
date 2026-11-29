"""Exercise shared API concurrency and rate-limit behavior."""

from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import sleep

import pytest

from contribution_analytics.api_scheduler import APIScheduler


def test_scheduler_bounds_concurrency():
    """Independent workers cannot exceed the process-wide request budget."""
    scheduler = APIScheduler(2)
    lock = Lock()
    active = peak = 0

    def worker(_):
        """Simulate a request holding one global slot."""
        nonlocal active, peak
        with scheduler.slot():
            with lock:
                active += 1
                peak = max(peak, active)
            sleep(0.02)
            with lock:
                active -= 1

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))
    assert peak == 2


def test_scheduler_distinguishes_permission_and_throttle():
    """Permission failures do not trigger waits; long rate limits fail fast."""
    scheduler = APIScheduler(1, max_wait=0)
    assert not scheduler.observe(403, {}, "permission denied")
    assert scheduler.observe(429, {"Retry-After": "60"})
    with pytest.raises(RuntimeError, match="rate limit"), scheduler.slot():
        pytest.fail("A rate-limited request was dispatched")


@pytest.mark.parametrize(
    ("headers", "expected_delay"),
    [({"Retry-After": "bad"}, 60), ({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "120"}, 20), ({}, 60)],
)
def test_scheduler_backoff_variants(headers, expected_delay, monkeypatch):
    """Malformed retry values and primary exhaustion retain bounded, explicit backoff."""
    from unittest.mock import Mock

    from contribution_analytics import api_scheduler

    scheduler = APIScheduler(4)
    monkeypatch.setattr(api_scheduler, "time", lambda: 100)
    defer = Mock()
    monkeypatch.setattr(scheduler, "defer", defer)
    assert scheduler.observe(429, headers)
    defer.assert_called_once_with(expected_delay)
    assert scheduler.metrics() == {"HTTP 429": 1}
