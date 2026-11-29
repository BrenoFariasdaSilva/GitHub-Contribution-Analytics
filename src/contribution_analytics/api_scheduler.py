"""Shared GitHub API concurrency and bounded rate-limit backpressure."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from threading import Condition, Lock
from time import monotonic, time


class APIScheduler:
    """Coordinate every repository and transport through a single request budget."""

    def __init__(self, limit: int, *, max_wait: float = 30):
        """Set a process-wide concurrency limit and maximum automatic rate-limit wait."""
        self.limit = limit
        self.capacity = limit
        self.active = 0
        self.successes = 0
        self.lock = Lock()
        self.condition = Condition(self.lock)
        self.blocked_until = 0.0
        self.max_wait = max_wait
        self.counts: Counter[str] = Counter()

    def defer(self, seconds: float) -> None:
        """Honor the longest observed backoff across workers."""
        with self.condition:
            self.blocked_until = max(self.blocked_until, monotonic() + max(1, seconds))
            self.capacity = max(1, self.capacity // 2)
            self.successes = 0
            self.counts["concurrency reductions"] += 1
            self.condition.notify_all()

    @contextmanager
    def slot(self):
        """Acquire an API slot and fail rather than wait indefinitely for a rate reset."""
        deadline = None
        with self.condition:
            while True:
                delay = self.blocked_until - monotonic()
                if delay > 0:
                    if deadline is None:
                        deadline = monotonic() + self.max_wait
                    if monotonic() + delay > deadline:
                        raise RuntimeError("GitHub API rate limit reached; retry after the server reset.")
                    self.condition.wait(delay)
                elif self.active < self.capacity:
                    self.active += 1
                    self.counts["dispatched API operations"] += 1
                    break
                else:
                    self.condition.wait()
        try:
            yield
        finally:
            with self.condition:
                self.active -= 1
                self.condition.notify_all()

    def metrics(self) -> dict[str, int]:
        """Return a thread-safe snapshot; CLI pagination is counted as one operation."""
        with self.lock:
            return dict(self.counts)

    def succeeded(self) -> None:
        """Gradually recover capacity after successful operations in either transport."""
        with self.condition:
            if self.capacity < self.limit and monotonic() >= self.blocked_until:
                self.successes += 1
                if self.successes >= 20:
                    self.capacity += 1
                    self.successes = 0
                    self.counts["concurrency recoveries"] += 1
                    self.condition.notify_all()

    def observe(self, status: int, headers: dict, message: str = "") -> bool:
        """Record primary/secondary throttling without treating permission denial as a retry."""
        with self.condition:
            self.counts[f"HTTP {status}"] += 1
        if 200 <= status < 400 and headers.get("X-RateLimit-Remaining") != "0":
            self.succeeded()
        remaining = headers.get("X-RateLimit-Remaining")
        exhausted = remaining == "0"
        throttled = status == 429 or (
            status == 403 and (exhausted or "rate limit" in message.lower() or "Retry-After" in headers)
        )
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
