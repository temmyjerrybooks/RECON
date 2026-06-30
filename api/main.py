"""FastAPI application factory — the passive-plane portal backend.

Wires the DB pool (lifespan), CORS for the portal origin, and the routers. The
authorization story is in deps.py (role checks) + db.py/migration 002 (RLS); this
file just assembles them.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from common.config import Settings, get_settings
from common.db import Database

from .auth import LoginRateLimiter
from .ratelimit import RateLimitMiddleware
from .routers import (
    assets,
    audit,
    auth,
    engagements,
    findings,
    jobs,
    overview,
    reports,
    session,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(
            settings.database_url,
            app_role=settings.db_app_role,
            min_size=settings.db_pool_min,
            max_size=settings.db_pool_max,
        )
        await db.connect()
        app.state.db = db
        try:
            yield
        finally:
            await db.close()

    app = FastAPI(title="Sentinel — Recon Platform API", version="0.1.0", lifespan=lifespan)

    # Make settings + the login brute-force limiter available to dependencies/routes.
    app.state.settings = settings
    app.state.login_limiter = LoginRateLimiter(
        per_minute=settings.login_rate_per_minute, burst=settings.login_rate_burst
    )

    # Order matters: add_middleware prepends, so the LAST added is OUTERMOST. Add the
    # rate limiter first, then CORS — so CORS wraps it and a 429 still carries CORS
    # headers (a browser must be able to read the rejection).
    app.add_middleware(
        RateLimitMiddleware,
        per_minute=settings.rate_limit_per_minute,
        burst=settings.rate_limit_burst,
        enabled=settings.rate_limit_enabled,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(auth.router)
    app.include_router(session.router)
    app.include_router(engagements.router)
    app.include_router(jobs.router)
    app.include_router(overview.router)
    app.include_router(assets.router)
    app.include_router(findings.router)
    app.include_router(reports.router)
    app.include_router(audit.router)

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
