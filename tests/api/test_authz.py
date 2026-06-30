"""Multi-tenancy + RBAC enforcement — the Phase 9 acceptance, proven at the API
directly (not via the UI).

Properties asserted:
  * unauthenticated / bad token            -> 401
  * client role cannot reach operator-only routes (triage, engagement list) -> 403
  * a client of tenant B cannot read tenant A's engagement                  -> 404
  * a client of tenant B sees ONLY tenant B's data (RLS isolation), never A's
  * an operator sees its own tenant's management data

Requires fastapi + httpx + asyncpg installed AND RECON_TEST_DATABASE_URL pointing
at a Postgres with db/001_core_schema.sql + db/002_portal_support.sql applied. The
connecting role must be able to SET ROLE recon_app (e.g. superuser in a throwaway
test DB). Skips cleanly otherwise. Seeds, runs, and deletes its own rows.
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
from common.db import Database  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


@pytest.fixture
async def seeded():
    """Seed two tenants (admin connection), yield tokens/ids, then clean up."""
    conn = await asyncpg.connect(DB_URL)
    result = await seed_demo(conn)
    await conn.close()
    try:
        yield result
    finally:
        conn = await asyncpg.connect(DB_URL)
        await cleanup_demo(conn, result.org_ids)
        await conn.close()


@pytest.fixture
async def client():
    app = create_app(Settings(database_url=DB_URL, db_app_role="recon_app"))
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield c


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


async def test_unauthenticated_is_401(client):
    assert (await client.get("/api/session/me")).status_code == 401
    assert (await client.get("/api/session/me", headers=_auth("garbage"))).status_code == 401


async def test_session_me_reports_true_role(client, seeded):
    r = await client.get("/api/session/me", headers=_auth(seeded.acme.operator_token))
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "operator"
    assert body["organization_id"] == seeded.acme.org_id


async def test_client_cannot_reach_operator_only_routes(client, seeded):
    cl = _auth(seeded.acme.client_token)
    assert (await client.get("/api/triage", headers=cl)).status_code == 403
    assert (await client.get("/api/engagements", headers=cl)).status_code == 403


async def test_operator_can_list_own_engagements(client, seeded):
    r = await client.get("/api/engagements", headers=_auth(seeded.acme.operator_token))
    assert r.status_code == 200
    ids = {e["id"] for e in r.json()}
    assert seeded.acme.engagement_id in ids
    assert seeded.globex.engagement_id not in ids  # other tenant never appears


async def test_cross_tenant_engagement_read_is_404(client, seeded):
    # Globex client asks for Acme's engagement by id -> hidden by RLS -> 404.
    r = await client.get(
        f"/api/engagements/{seeded.acme.engagement_id}",
        headers=_auth(seeded.globex.client_token),
    )
    assert r.status_code == 404


async def test_rls_guc_resets_after_exception_on_pooled_conn():
    """3a — a handler that sets tenant context then RAISES must not leave the GUC
    on the pooled connection. With a size-1 pool the same physical connection is
    reused, so a leak here is exactly the cross-tenant RLS failure we must prevent.
    """
    db = Database(DB_URL, app_role="recon_app", min_size=1, max_size=1)
    await db.connect()
    try:
        org_a = "00000000-0000-0000-0000-0000000000aa"
        with pytest.raises(RuntimeError):
            async with db.tenant_conn(org_id=org_a, role="operator", engagement_id=None) as conn:
                # context is live here...
                assert await conn.fetchval("SELECT current_setting('app.current_org', true)") == org_a
                raise RuntimeError("boom mid-request")  # ...then the handler blows up
        # The pooled connection is reused; its session must carry NO tenant context.
        async with db.pool.acquire() as raw:
            assert await raw.fetchval("SELECT current_setting('app.current_org', true)") in (None, "")
            assert await raw.fetchval("SELECT current_setting('app.current_role', true)") in (None, "")
    finally:
        await db.close()


async def test_kpis_are_tenant_isolated(client, seeded):
    # Acme client sees Acme's findings; Globex client sees none of Acme's.
    a = (await client.get("/api/overview/kpis", headers=_auth(seeded.acme.client_token))).json()
    b = (await client.get("/api/overview/kpis", headers=_auth(seeded.globex.client_token))).json()
    assert a["open_findings"]["value"] >= 3  # Acme has seeded open findings
    assert b["open_findings"]["value"] == 0  # Globex has none — no leakage from Acme
    # Acme's own engagement is readable by its client (auth-bar context).
    own = await client.get(
        f"/api/engagements/{seeded.acme.engagement_id}",
        headers=_auth(seeded.acme.client_token),
    )
    assert own.status_code == 200
    assert own.json()["includes"] == 2 and own.json()["excludes"] == 1
