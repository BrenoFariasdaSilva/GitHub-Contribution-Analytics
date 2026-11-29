"""Shared GitHub API concurrency and bounded rate-limit backpressure."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock
from time import monotonic, sleep, time


class APIScheduler:
    """Coordinate every repository and transport through a single request budget."""

    def __init__(self, limit: int, *, max_wait: float = 30):
        """Set a process-wide concurrency limit and maximum automatic rate-limit wait."""
        self.slots = BoundedSemaphore(limit)
        self.lock = Lock()
        self.blocked_until = 0.0
        self.max_wait = max_wait
        self.counts: Counter[str] = Counter()

    def defer(self, seconds: float) -> None:
        """Honor the longest observed backoff across workers."""
        with self.lock:
            self.blocked_until = max(self.blocked_until, monotonic() + max(1, seconds))

    @contextmanager
    def slot(self):
        """Acquire an API slot and fail rather than wait indefinitely for a rate reset."""
        with self.slots:
            deadline = monotonic() + self.max_wait
            while True:
                with self.lock:
                    delay = self.blocked_until - monotonic()
                if delay <= 0:
                    break
                if monotonic() + delay > deadline:
                    raise RuntimeError("GitHub API rate limit reached; retry after the server reset.")
                sleep(delay)
            with self.lock:
                self.counts["dispatched API operations"] += 1
            yield

    def metrics(self) -> dict[str, int]:
        """Return a thread-safe snapshot; CLI pagination is counted as one operation."""
        with self.lock:
            return dict(self.counts)

    def observe(self, status: int, headers: dict, message: str = "") -> bool:
        """Record primary/secondary throttling without treating permission denial as a retry."""
        with self.lock:
            self.counts[f"HTTP {status}"] += 1
        remaining = headers.get("X-RateLimit-Remaining")
        exhausted = remaining == "0"
        throttled = status == 429 or (status == 403 and (
            exhausted or "rate limit" in message.lower() or "Retry-After" in headers))
        if not throttled and not exhausted:
            return False
        try:
            if "Retry-After" in headers:
                delay = float(headers["Retry-After"])
            elif exhausted and "X-RateLimit-Reset" in headers:
                delay = float(headers["X-RateLimit-Reset"]) - time()
            else:
                delay = 60
        except (TypeError, ValueError, OverflowError):
            delay = 60
        self.defer(delay)
        return throttled
