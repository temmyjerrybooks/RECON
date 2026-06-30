"""Session layer: create / look up / revoke server-side sessions, plus the
brute-force limiter for the login endpoint.

All session DB access runs on a NON-tenant connection (db.role_conn) because auth
happens BEFORE a tenant context exists — exactly like the app_users token lookup.
The cookie carries a random token; we only ever store/compare its sha256.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from common.db import Database

from .security import (
    Principal,
    hash_session_token,
    new_csrf_token,
    new_session_token,
)


@dataclass(frozen=True)
class AuthContext:
    """The authenticated request context. `via` distinguishes a real cookie
    session from the dev-only token fallback (which skips CSRF)."""

    principal: Principal
    via: str  # "session" | "devtoken"
    csrf_token: Optional[str] = None
    session_id: Optional[str] = None


async def create_session(db: Database, *, user_id: str, ttl_hours: int) -> tuple[str, str]:
    """Issue a session for an authenticated user. Returns (raw_cookie_token,
    csrf_token). Only the token's sha256 is persisted."""
    raw = new_session_token()
    csrf = new_csrf_token()
    expires = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    async with db.role_conn() as conn:
        await conn.execute(
            """
            INSERT INTO sessions (user_id, token_sha256, csrf_token, expires_at)
            VALUES ($1, $2, $3, $4)
            """,
            user_id, hash_session_token(raw), csrf, expires,
        )
    return raw, csrf


async def lookup_session(db: Database, raw_token: str) -> Optional[AuthContext]:
    """Resolve a cookie token to an AuthContext, or None if absent/expired/revoked
    or the user is inactive."""
    if not raw_token:
        return None
    async with db.role_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT s.id AS session_id, s.csrf_token,
                   u.id AS user_id, u.display_name, u.role::text AS role,
                   u.organization_id, u.engagement_id
              FROM sessions s
              JOIN app_users u ON u.id = s.user_id
             WHERE s.token_sha256 = $1
               AND s.revoked_at IS NULL
               AND s.expires_at > now()
               AND u.is_active
            """,
            hash_session_token(raw_token),
        )
    if row is None:
        return None
    principal = Principal(
        user_id=str(row["user_id"]),
        display_name=row["display_name"],
        role=row["role"],
        organization_id=str(row["organization_id"]),
        engagement_id=str(row["engagement_id"]) if row["engagement_id"] else None,
    )
    return AuthContext(
        principal=principal,
        via="session",
        csrf_token=row["csrf_token"],
        session_id=str(row["session_id"]),
    )


async def revoke_session(db: Database, raw_token: str) -> None:
    """Logout / revoke. Idempotent — revoking an unknown token is a no-op."""
    if not raw_token:
        return
    async with db.role_conn() as conn:
        await conn.execute(
            "UPDATE sessions SET revoked_at = now() WHERE token_sha256 = $1 AND revoked_at IS NULL",
            hash_session_token(raw_token),
        )


class LoginRateLimiter:
    """Per-key (client IP) token bucket dedicated to the login endpoint, far
    stricter than the global middleware. In-process; back with Redis for multi-
    worker deployments (same interface)."""

    def __init__(self, *, per_minute: int, burst: int, clock=time.monotonic) -> None:
        self._rate = per_minute / 60.0
        self._cap = float(max(1, burst))
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}

    def check(self, key: str) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds). Consumes a token when allowed."""
        now = self._clock()
        tokens, last = self._buckets.get(key, (self._cap, now))
        tokens = min(self._cap, tokens + (now - last) * self._rate)
        if tokens >= 1.0:
            self._buckets[key] = (tokens - 1.0, now)
            return True, 0
        self._buckets[key] = (tokens, now)
        retry = math.ceil((1.0 - tokens) / self._rate) if self._rate > 0 else 60
        return False, max(1, retry)
