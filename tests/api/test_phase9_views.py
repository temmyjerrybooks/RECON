"""Phase 9 remainder — the new portal-backing endpoints + the scope POST, proven
at the API directly (not via the UI).

Properties asserted:
  * assets / findings / reports are tenant-isolated under RLS (a client of tenant B
    never sees tenant A's rows), and a cross-tenant asset drawer read -> 404.
  * the audit log is operator-only (client -> 403).
  * POSTing a scope (client letter OR bounty policy) persists canonical targets
    that ENFORCE correctly through the DB chokepoint is_in_scope(): in-scope ALLOW,
    excluded DENY, out-of-scope DENY — exclusions win.  ← the §9 acceptance.
  * the scope POST replaces the prior active scope, is audited, is operator-only,
    fails closed cross-tenant (404), and rejects an invalid form (422).

Requires fastapi + httpx + asyncpg AND RECON_TEST_DATABASE_URL pointing at a
Postgres with db/001..db/008 applied. The connecting role must be able to SET ROLE
recon_app (superuser in a throwaway DB). Skips cleanly otherwise. Seeds + cleans up.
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


@pytest.fixture
async def client():
    app = create_app(Settings(database_url=DB_URL, db_app_role="recon_app"))
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            yield c


def _auth(token: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"} if token else {}


# --- read views: tenant isolation -------------------------------------------


async def test_assets_are_tenant_isolated(client, seeded):
    acme = (await client.get("/api/assets", headers=_auth(seeded.acme.client_token))).json()
    globex = (await client.get("/api/assets", headers=_auth(seeded.globex.client_token))).json()
    acme_keys = {a["canonical_key"] for a in acme}
    globex_keys = {a["canonical_key"] for a in globex}
    assert "api.acme.com" in acme_keys
    assert globex_keys == {"www.globex.io", "portal.globex.io"}
    assert acme_keys.isdisjoint(globex_keys)  # no cross-tenant leakage


async def test_findings_are_tenant_isolated(client, seeded):
    acme = (await client.get("/api/findings", headers=_auth(seeded.acme.client_token))).json()
    globex = (await client.get("/api/findings", headers=_auth(seeded.globex.client_token))).json()
    assert len(acme) >= 4  # Acme has seeded findings
    assert globex == []  # Globex has none — no leakage from Acme


async def test_asset_observations_cross_tenant_is_404(client, seeded):
    # Get an Acme asset id as the Acme client...
    acme = (await client.get("/api/assets", headers=_auth(seeded.acme.client_token))).json()
    asset_id = acme[0]["id"]
    # ...then the Globex client asks for its observations -> hidden by RLS -> 404.
    r = await client.get(
        f"/api/assets/{asset_id}/observations", headers=_auth(seeded.globex.client_token)
    )
    assert r.status_code == 404


async def test_reports_client_reads_own_only(client, seeded):
    conn = await asyncpg.connect(DB_URL)
    try:
        await conn.execute(
            """
            INSERT INTO reports (organization_id, engagement_id, code, title, format,
                                 finding_count, summary, body)
            VALUES ($1, $2, 'R-TEST-1', 'Acme summary', 'Markdown', 2, 'two findings', '# Acme')
            """,
            seeded.acme.org_id,
            seeded.acme.engagement_id,
        )
    finally:
        await conn.close()

    acme = (await client.get("/api/reports", headers=_auth(seeded.acme.client_token))).json()
    globex = (await client.get("/api/reports", headers=_auth(seeded.globex.client_token))).json()
    assert [r["code"] for r in acme] == ["R-TEST-1"]
    assert globex == []  # Globex never sees Acme's report

    rid = acme[0]["id"]
    body = await client.get(f"/api/reports/{rid}", headers=_auth(seeded.acme.client_token))
    assert body.status_code == 200 and body.json()["body"] == "# Acme"
    # Globex client cannot read Acme's report by id either.
    assert (await client.get(f"/api/reports/{rid}", headers=_auth(seeded.globex.client_token))).status_code == 404


async def test_audit_is_operator_only(client, seeded):
    assert (await client.get("/api/audit", headers=_auth(seeded.acme.client_token))).status_code == 403
    assert (await client.get("/api/audit", headers=_auth(seeded.acme.operator_token))).status_code == 200


# --- scope POST: persists + ENFORCES (the §9 acceptance) ---------------------


async def _is_in_scope(eng_id: str, target: str) -> bool:
    """Evaluate the DB chokepoint directly (admin conn bypasses RLS)."""
    conn = await asyncpg.connect(DB_URL)
    try:
        return await conn.fetchval("SELECT is_in_scope($1, $2)", eng_id, target)
    finally:
        await conn.close()


async def _active_scope_count(eng_id: str) -> int:
    conn = await asyncpg.connect(DB_URL)
    try:
        return await conn.fetchval(
            "SELECT count(*) FROM scope_records WHERE engagement_id=$1 AND is_active", eng_id
        )
    finally:
        await conn.close()


async def test_scope_post_persists_and_enforces(client, seeded):
    eng = seeded.acme.engagement_id
    body = {
        "source_kind": "client_letter",
        "form": {
            "in_scope": ["*.acme.com", "203.0.113.0/24"],
            "out_of_scope": ["payments.acme.com"],
            "allowed_test_types": ["recon_active", "web_owasp"],
            "max_requests_per_minute": 90,
        },
        "roe_level": 3,
    }
    r = await client.post(
        f"/api/engagements/{eng}/scope", json=body, headers=_auth(seeded.acme.operator_token)
    )
    assert r.status_code == 200, r.text
    summary = r.json()
    assert summary["includes"] == 2 and summary["excludes"] == 1
    assert summary["roe_level"] == 3

    # Replaced the seed's prior scope — exactly one active record remains.
    assert await _active_scope_count(eng) == 1

    # The persisted canonical targets enforce correctly via the DB chokepoint:
    assert await _is_in_scope(eng, "api.acme.com") is True          # *.acme.com include
    assert await _is_in_scope(eng, "203.0.113.42") is True          # cidr include
    assert await _is_in_scope(eng, "payments.acme.com") is False    # exclusion wins
    assert await _is_in_scope(eng, "evil.com") is False             # not in scope


async def test_scope_post_is_audited(client, seeded):
    eng = seeded.acme.engagement_id
    body = {
        "source_kind": "client_letter",
        "form": {"in_scope": ["*.acme.com"], "out_of_scope": []},
    }
    await client.post(
        f"/api/engagements/{eng}/scope", json=body, headers=_auth(seeded.acme.operator_token)
    )
    audit = (await client.get("/api/audit", headers=_auth(seeded.acme.operator_token))).json()
    scope_rows = [a for a in audit if a["action"] == "scope.update"]
    assert scope_rows and scope_rows[0]["decision"] == "allow"


async def test_bounty_policy_scope_persists_and_enforces(client, seeded):
    eng = seeded.acme.engagement_id
    body = {
        "source_kind": "bounty_policy",
        "form": {
            "scope": [
                {"asset_identifier": "*.acme.com", "asset_type": "WILDCARD", "eligible": True},
                {"asset_identifier": "payments.acme.com", "asset_type": "URL", "eligible": False},
            ],
            "permitted_tests": ["recon_active"],
        },
    }
    r = await client.post(
        f"/api/engagements/{eng}/scope", json=body, headers=_auth(seeded.acme.operator_token)
    )
    assert r.status_code == 200, r.text
    assert await _is_in_scope(eng, "shop.acme.com") is True
    assert await _is_in_scope(eng, "payments.acme.com") is False


async def test_scope_post_requires_operator(client, seeded):
    eng = seeded.acme.engagement_id
    body = {"source_kind": "client_letter", "form": {"in_scope": ["*.acme.com"]}}
    r = await client.post(f"/api/engagements/{eng}/scope", json=body, headers=_auth(seeded.acme.client_token))
    assert r.status_code == 403


async def test_scope_post_cross_tenant_is_404(client, seeded):
    # Acme operator aims a scope at Globex's engagement -> hidden by RLS -> 404.
    body = {"source_kind": "client_letter", "form": {"in_scope": ["*.globex.io"]}}
    r = await client.post(
        f"/api/engagements/{seeded.globex.engagement_id}/scope",
        json=body,
        headers=_auth(seeded.acme.operator_token),
    )
    assert r.status_code == 404
    # And nothing was written to Globex's scope.
    assert await _active_scope_count(seeded.globex.engagement_id) == 0


async def test_scope_post_invalid_form_is_422(client, seeded):
    eng = seeded.acme.engagement_id
    body = {"source_kind": "client_letter", "form": {"in_scope": [], "out_of_scope": ["x.acme.com"]}}
    r = await client.post(
        f"/api/engagements/{eng}/scope", json=body, headers=_auth(seeded.acme.operator_token)
    )
    assert r.status_code == 422
