"""Small, dependency-free helpers for retries and per-subject rate limits."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

log = logging.getLogger("parity_lab.resilience")


def retry_call[T](
    fn: Callable[[], T],
    *,
    attempts: int,
    base_delay: float,
    retry_on: tuple[type[BaseException], ...],
    what: str,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call `fn`, retrying on `retry_on` with exponential backoff (base, 2x base, 4x base...).

    Use it only for idempotent work: connection set-up and reads. The last error is re-raised unchanged.
    """
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except retry_on as exc:
            if attempt == attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            log.warning("retrying", extra={"what": what, "attempt": attempt, "error": type(exc).__name__})
            sleep(delay)
    raise AssertionError("unreachable")  # pragma: no cover


class RateLimiter:
    """A token bucket per key (the token subject). Thread safe. `per_minute=0` allows everything."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000) -> None:
        self._rate = per_minute / 60.0
        self._capacity = float(per_minute)
        self._clock = clock
        self._max_keys = max_keys
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._capacity > 0

    def allow(self, key: str) -> bool:
        if not self.enabled:
            return True
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.get(key, (self._capacity, now))
            tokens = min(self._capacity, tokens + (now - last) * self._rate)
            allowed = tokens >= 1.0
            if allowed:
                tokens -= 1.0
            if key not in self._buckets and len(self._buckets) >= self._max_keys:
                self._buckets.clear()
            self._buckets[key] = (tokens, now)
            return allowed
