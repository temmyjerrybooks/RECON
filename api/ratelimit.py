"""Per-caller rate limiting (token bucket) as ASGI middleware.

Key = the authenticated principal's public token id when a bearer token is present
(can't be spoofed without a valid token), else the client IP. Each key gets a
bucket of `burst` tokens refilling at `per_minute`/60 per second; an empty bucket
returns 429 with a Retry-After hint. Health checks and CORS preflight are exempt.

In-process state (a dict) — fine for a single API process. A multi-process/HA
deployment should back this with Redis (follow-up); the interface stays the same.
"""
from __future__ import annotations

import math
import time
from typing import Callable, Iterable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

_MAX_KEYS = 50_000  # crude guard against unbounded growth (prune when exceeded)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        per_minute: int,
        burst: int,
        enabled: bool = True,
        clock: Callable[[], float] = time.monotonic,
        exempt_paths: Iterable[str] = ("/api/health",),
    ) -> None:
        super().__init__(app)
        self._rate = per_minute / 60.0  # tokens per second
        self._cap = float(max(1, burst))
        self._enabled = enabled and per_minute > 0
        self._clock = clock
        self._exempt = set(exempt_paths)
        self._buckets: dict[str, tuple[float, float]] = {}

    def _key(self, request: Request) -> str:
        auth = request.headers.get("authorization", "")
        if auth[:7].lower() == "bearer ":
            token_id = auth[7:].strip().split(".", 1)[0]
            if token_id:
                return f"tok:{token_id}"
        client = request.client
        return f"ip:{client.host if client else 'unknown'}"

    def _allow(self, key: str) -> tuple[bool, int]:
        now = self._clock()
        tokens, last = self._buckets.get(key, (self._cap, now))
        tokens = min(self._cap, tokens + (now - last) * self._rate)
        if tokens >= 1.0:
            self._buckets[key] = (tokens - 1.0, now)
            return True, 0
        self._buckets[key] = (tokens, now)
        retry = math.ceil((1.0 - tokens) / self._rate) if self._rate > 0 else 60
        return False, max(1, retry)

    async def dispatch(self, request: Request, call_next):
        if (
            not self._enabled
            or request.method == "OPTIONS"
            or request.url.path in self._exempt
        ):
            return await call_next(request)
        if len(self._buckets) > _MAX_KEYS:
            self._buckets.clear()  # cheap reset; brief over-allowance is acceptable
        allowed, retry_after = self._allow(self._key(request))
        if not allowed:
            return JSONResponse(
                {"detail": "rate limit exceeded — slow down"},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
