"""Per-scope rate limiting — a token bucket honoring the RoE's req/min cap.

Aggression is a dial, but it stays inside the rate the engagement signed for. The
bucket is async-safe (a lock serializes refill+take) so concurrent workers sharing
one limiter can't collectively exceed the cap. The clock is injectable so the math
is tested deterministically without real sleeps.
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional


class RateLimiter:
    def __init__(
        self,
        rate_per_min: int,
        *,
        capacity: Optional[int] = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Optional[Callable[[float], "object"]] = None,
    ) -> None:
        if rate_per_min <= 0:
            raise ValueError("rate_per_min must be > 0")
        self._rate = rate_per_min / 60.0  # tokens per second
        self._capacity = float(capacity if capacity is not None else max(1, rate_per_min))
        self._tokens = self._capacity
        self._clock = clock
        self._sleep = sleep or asyncio.sleep
        self._last = clock()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = self._clock()
        elapsed = max(0.0, now - self._last)
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last = now

    def try_acquire(self, n: int = 1) -> bool:
        """Non-blocking: take n tokens if available, else return False. (Used by
        tests to prove enforcement without waiting.)"""
        self._refill()
        if self._tokens >= n:
            self._tokens -= n
            return True
        return False

    async def acquire(self, n: int = 1) -> None:
        """Block until n tokens are available, then take them. Serialized so two
        concurrent callers can't both overdraw the bucket."""
        async with self._lock:
            while True:
                self._refill()
                if self._tokens >= n:
                    self._tokens -= n
                    return
                deficit = n - self._tokens
                await self._sleep(deficit / self._rate)


class NullRateLimiter:
    """No-op limiter (unlimited) — when a scope sets no req/min cap."""

    def try_acquire(self, n: int = 1) -> bool:
        return True

    async def acquire(self, n: int = 1) -> None:
        return None
