"""Authentication routes: login (issue a session cookie) and logout (revoke it).

  POST /api/auth/login   — email + password -> HttpOnly session cookie + CSRF token.
                           Brute-force limited; constant-time credential check.
  POST /api/auth/logout  — revoke the session server-side and clear the cookie.

Login is intentionally NOT CSRF-protected (it establishes the session); logout is
(it's state-changing and runs under an existing session).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from common.config import Settings, get_settings

from ..auth import AuthContext, create_session, revoke_session
from ..deps import authenticate, get_db, require_csrf
from ..schemas import LoginIn, SessionInfoOut
from ..security import hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# A fixed dummy hash so a login for an unknown email costs the same time as a wrong
# password — avoids a timing oracle for user enumeration.
_DUMMY_HASH = hash_password("dummy-password-for-constant-time-compare")


def _settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", None) or get_settings()


def _client_key(request: Request) -> str:
    client = request.client
    return client.host if client else "unknown"


def _set_session_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )


@router.post("/login", response_model=SessionInfoOut)
async def login(payload: LoginIn, request: Request, response: Response) -> SessionInfoOut:
    settings = _settings(request)
    db = get_db(request)

    # Brute-force limiter (per client IP), on top of the global middleware.
    limiter = getattr(request.app.state, "login_limiter", None)
    if limiter is not None:
        allowed, retry = limiter.check(_client_key(request))
        if not allowed:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "too many login attempts — try again later",
                headers={"Retry-After": str(retry)},
            )

    async with db.role_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, display_name, role::text AS role, organization_id, engagement_id,
                   password_hash
              FROM app_users
             WHERE lower(email) = lower($1) AND is_active
            """,
            payload.email,
        )

    stored = row["password_hash"] if row and row["password_hash"] else _DUMMY_HASH
    ok = verify_password(payload.password, stored)
    if not row or not row["password_hash"] or not ok:
        # Generic message + constant-time path: don't reveal which factor failed.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid email or password")

    raw_token, csrf = await create_session(
        db, user_id=str(row["id"]), ttl_hours=settings.session_ttl_hours
    )
    _set_session_cookie(response, settings, raw_token)

    return SessionInfoOut(
        display_name=row["display_name"],
        role=row["role"],  # type: ignore[arg-type]
        organization_id=str(row["organization_id"]),
        engagement_id=str(row["engagement_id"]) if row["engagement_id"] else None,
        csrf_token=csrf,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(authenticate),
    _csrf: None = Depends(require_csrf),
) -> Response:
    settings = _settings(request)
    cookie = request.cookies.get(settings.session_cookie_name)
    if cookie:
        await revoke_session(get_db(request), cookie)
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        samesite=settings.session_cookie_samesite,
        secure=settings.cookie_secure,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
