"""FastAPI dependencies: authenticate the principal (cookie session, with a
dev-only token fallback), enforce role + CSRF, and hand out an RLS-scoped DB
connection.

The safety boundaries live here:
  * authenticate — resolves the request to a principal from the SERVER-side
                   session (cookie). A bearer-token fallback exists ONLY in dev
                   (RECON_ENVIRONMENT=dev) for tests/local use; in prod the only
                   accepted credential is the session cookie.
  * require_operator — operator-only routes (Engagements, Triage, Audit).
  * require_csrf     — state-changing (non-GET) routes verify the synchronizer
                       CSRF token against the session (skipped for the dev-token
                       path, which has no cookie/CSRF).
  * tenant_db        — every data query runs with RLS GUCs set from the
                       AUTHENTICATED principal, never from client input.
The role/tenant always come from the server-side principal.
"""
from __future__ import annotations

import hmac
from typing import AsyncIterator, Optional

from fastapi import Depends, HTTPException, Request, status

from common.config import Settings, get_settings
from common.db import Database

from .auth import AuthContext, lookup_session
from .security import Principal, split_token, verify_secret


def get_db(request: Request) -> Database:
    return request.app.state.db


def _settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        return None
    return parts[1].strip()


async def _devtoken_context(token: str, db: Database) -> Optional[AuthContext]:
    """The pre-session dev auth: bearer '<token_id>.<secret>'. DEV ONLY."""
    parts = split_token(token)
    if parts is None:
        return None
    token_id, secret = parts
    async with db.role_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, display_name, role::text AS role, organization_id, engagement_id,
                   secret_sha256
              FROM app_users
             WHERE token_id = $1 AND is_active
            """,
            token_id,
        )
    if row is None or not verify_secret(secret, row["secret_sha256"]):
        return None
    principal = Principal(
        user_id=str(row["id"]),
        display_name=row["display_name"],
        role=row["role"],
        organization_id=str(row["organization_id"]),
        engagement_id=str(row["engagement_id"]) if row["engagement_id"] else None,
    )
    return AuthContext(principal=principal, via="devtoken")


async def authenticate(request: Request, db: Database = Depends(get_db)) -> AuthContext:
    """Resolve the request to an AuthContext or raise 401. Session cookie first;
    dev-token fallback only when RECON_ENVIRONMENT=dev."""
    settings = _settings(request)

    # 1) Real session cookie (the production path).
    cookie = request.cookies.get(settings.session_cookie_name)
    if cookie:
        ctx = await lookup_session(db, cookie)
        if ctx is not None:
            return ctx

    # 2) Dev-only bearer-token fallback (tests / local).
    if settings.is_dev:
        token = _bearer(request.headers.get("authorization"))
        if token:
            ctx = await _devtoken_context(token, db)
            if ctx is not None:
                return ctx

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "authentication required")


async def get_principal(ctx: AuthContext = Depends(authenticate)) -> Principal:
    return ctx.principal


def require_operator(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.is_operator:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "operator role required")
    return principal


async def require_csrf(request: Request, ctx: AuthContext = Depends(authenticate)) -> None:
    """Synchronizer CSRF check for state-changing requests. The dev-token path
    (no cookie, no CSRF) is exempt; real sessions must present a matching
    X-CSRF-Token header."""
    if ctx.via == "devtoken":
        return
    header = request.headers.get("x-csrf-token", "")
    if not header or not ctx.csrf_token or not hmac.compare_digest(header, ctx.csrf_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "missing or invalid CSRF token")


async def tenant_db(
    principal: Principal = Depends(get_principal),
    db: Database = Depends(get_db),
) -> AsyncIterator[object]:
    async with db.tenant_conn(
        org_id=principal.organization_id,
        role=principal.role,
        engagement_id=principal.engagement_id,
    ) as conn:
        yield conn
