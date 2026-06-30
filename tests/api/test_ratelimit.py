"""Rate-limit middleware: 429 under load, Retry-After, refill, and per-caller
isolation. Tested on a minimal app with an injected clock — deterministic, no
sleeps, no DB."""
from __future__ import annotations

import pytest

pytest.importorskip("httpx")

from httpx import ASGITransport, AsyncClient  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.responses import PlainTextResponse  # noqa: E402
from starlette.routing import Route  # noqa: E402

from api.ratelimit import RateLimitMiddleware  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _app(clock, *, per_minute=60, burst=3):
    async def ping(_request):
        return PlainTextResponse("ok")

    async def health(_request):
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/ping", ping), Route("/api/health", health)])
    app.add_middleware(
        RateLimitMiddleware, per_minute=per_minute, burst=burst, clock=clock
    )
    return app


def _client(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://t")


async def test_burst_then_429_with_retry_after():
    clock = Clock()
    async with _client(_app(clock, per_minute=60, burst=3)) as c:
        for _ in range(3):
            assert (await c.get("/ping")).status_code == 200
        r = await c.get("/ping")  # 4th in the same instant -> limited
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) >= 1


async def test_refill_allows_again():
    clock = Clock()
    async with _client(_app(clock, per_minute=60, burst=2)) as c:
        assert (await c.get("/ping")).status_code == 200
        assert (await c.get("/ping")).status_code == 200
        assert (await c.get("/ping")).status_code == 429
        clock.t += 1.1  # 60/min = 1 token/sec -> ~1 token back
        assert (await c.get("/ping")).status_code == 200


async def test_health_is_exempt():
    clock = Clock()
    async with _client(_app(clock, per_minute=60, burst=1)) as c:
        for _ in range(5):
            assert (await c.get("/api/health")).status_code == 200


async def test_per_principal_isolation():
    clock = Clock()
    async with _client(_app(clock, per_minute=60, burst=1)) as c:
        a = {"Authorization": "Bearer tokA.secret"}
        b = {"Authorization": "Bearer tokB.secret"}
        assert (await c.get("/ping", headers=a)).status_code == 200
        assert (await c.get("/ping", headers=a)).status_code == 429  # A exhausted
        assert (await c.get("/ping", headers=b)).status_code == 200  # B independent


async def test_disabled_passes_through():
    clock = Clock()
    app = _app(clock, per_minute=0, burst=1)  # per_minute=0 disables
    async with _client(app) as c:
        for _ in range(10):
            assert (await c.get("/ping")).status_code == 200
