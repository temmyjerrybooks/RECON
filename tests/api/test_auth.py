"""Session authentication — login, session enforcement, logout, CSRF, and the
login brute-force limiter, proven at the API. Requires fastapi + httpx + asyncpg +
RECON_TEST_DATABASE_URL (db/001..009 applied). Skips cleanly otherwise.

The existing tenant-isolation/role tests (test_authz, test_phase9_views,
test_triage_isolation) continue to assert their properties under this new auth;
they run in dev mode, where the bearer-token fallback stays active.
"""
from __future__ import annotations

import os

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
asyncpg = pytest.importorskip("asyncpg")

from httpx import ASGITransport, AsyncClient  # noqa: E402

from api.main import create_app  # noqa: E402
from api.seed import cleanup_demo, seed_demo  # noqa: E402
from common.config import Settings  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


@pytest.fixture
async def seeded():
    conn = await asyncpg.connect(DB_URL)
    result = await seed_demo(conn)
    await conn.close()
    try:
        yield result
    finally:
        conn = await asyncpg.connect(DB_URL)
        await cleanup_demo(conn, result.org_ids)
        await conn.close()


def _app(**overrides):
    settings = Settings(database_url=DB_URL, db_app_role="recon_app", **overrides)
    return create_app(settings)


@pytest.fixture
async def client():
    # Dev mode -> cookie_secure is relaxed so the cookie works over http (test).
    app = _app(environment="dev")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            yield c


# --- login success / failure ------------------------------------------------


async def test_login_success_sets_cookie_and_returns_csrf(client, seeded):
    r = await client.post(
        "/api/auth/login",
        json={"email": seeded.acme.operator_email, "password": seeded.demo_password},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["role"] == "operator"
    assert body["organization_id"] == seeded.acme.org_id
    assert body["csrf_token"]
    # Session cookie set, HttpOnly.
    setc = r.headers.get("set-cookie", "")
    assert "recon_session=" in setc and "HttpOnly" in setc
    # And it actually authenticates a follow-up request (cookie jar carries it).
    me = await client.get("/api/session/me")
    assert me.status_code == 200 and me.json()["role"] == "operator"


async def test_login_wrong_password_is_401(client, seeded):
    r = await client.post(
        "/api/auth/login",
        json={"email": seeded.acme.operator_email, "password": "not-the-password"},
    )
    assert r.status_code == 401
    assert "set-cookie" not in r.headers


async def test_login_unknown_email_is_401(client, seeded):
    r = await client.post(
        "/api/auth/login", json={"email": "nobody@nowhere.test", "password": "x"}
    )
    assert r.status_code == 401


# --- session required -------------------------------------------------------


async def test_unauthenticated_request_is_401(client):
    assert (await client.get("/api/session/me")).status_code == 401
    assert (await client.get("/api/overview/kpis")).status_code == 401


async def test_prod_ignores_dev_bearer_token(seeded):
    # In prod, the dev-token fallback is OFF: a bearer token must NOT authenticate.
    app = _app(environment="prod")
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            r = await c.get(
                "/api/session/me",
                headers={"Authorization": f"Bearer {seeded.acme.operator_token}"},
            )
            assert r.status_code == 401


# --- logout invalidates the session -----------------------------------------


async def test_logout_invalidates_session(client, seeded):
    login = await client.post(
        "/api/auth/login",
        json={"email": seeded.acme.client_email, "password": seeded.demo_password},
    )
    csrf = login.json()["csrf_token"]
    assert (await client.get("/api/session/me")).status_code == 200

    out = await client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 204
    # Same client (cookie cleared / session revoked) -> no longer authenticated.
    assert (await client.get("/api/session/me")).status_code == 401


# --- login brute-force limiter ----------------------------------------------


async def test_login_rate_limit_returns_429(seeded):
    # burst=2 so the limiter trips deterministically and fast.
    app = _app(environment="dev", login_rate_per_minute=2, login_rate_burst=2)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
            codes = []
            for _ in range(4):
                r = await c.post(
                    "/api/auth/login",
                    json={"email": seeded.acme.operator_email, "password": "wrong"},
                )
                codes.append(r.status_code)
            assert 429 in codes  # the limiter kicks in before the burst is exhausted forever
            last = await c.post(
                "/api/auth/login",
                json={"email": seeded.acme.operator_email, "password": "wrong"},
            )
            assert last.status_code == 429
            assert int(last.headers["Retry-After"]) >= 1


# --- CSRF on state-changing requests ----------------------------------------


async def test_csrf_required_on_state_change(client, seeded):
    login = await client.post(
        "/api/auth/login",
        json={"email": seeded.acme.operator_email, "password": seeded.demo_password},
    )
    csrf = login.json()["csrf_token"]
    eng = seeded.acme.engagement_id
    body = {"source_kind": "client_letter", "form": {"in_scope": ["*.acme.com"]}}

    # No CSRF header -> rejected.
    forged = await client.post(f"/api/engagements/{eng}/scope", json=body)
    assert forged.status_code == 403

    # Correct CSRF header -> allowed.
    ok = await client.post(
        f"/api/engagements/{eng}/scope", json=body, headers={"X-CSRF-Token": csrf}
    )
    assert ok.status_code == 200, ok.text
