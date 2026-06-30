"""Engage bridge (Phase A) — operator dispatches a GATED active-plane job.

Safety properties asserted:
  * engage is operator-only (client -> 403) and requires auth (no token -> 401);
  * the GATE holds at dispatch: an engagement with NO active authorized scope can't
    be engaged (-> 409) — dispatching never bypasses the authorization binding;
  * a valid engage queues a job AND writes an `engage.request` allow to the audit log;
  * only one live job per engagement (second engage -> 409);
  * jobs are tenant-isolated: an operator can't engage or read another tenant's
    engagement/job (-> 404 via RLS);
  * approve is a real state machine: only a paused-on-critical job can be approved,
    and approval is audited.

Requires fastapi + httpx + asyncpg AND RECON_TEST_DATABASE_URL pointing at a
Postgres with db/001..db/010 applied. Skips cleanly otherwise.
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


async def _new_engagement_without_scope(org_id: str) -> str:
    """Insert a bare Acme-org engagement (no scope) via an admin conn (bypasses RLS)."""
    conn = await asyncpg.connect(DB_URL)
    try:
        return str(
            await conn.fetchval(
                """
                INSERT INTO engagements (organization_id, kind, status, name, active_window,
                                         roe_level, roe_text)
                VALUES ($1, 'client_pentest', 'active', 'No-scope eng',
                        tstzrange(now(), now() + interval '7 days', '[)'), 1, 'x')
                RETURNING id
                """,
                org_id,
            )
        )
    finally:
        await conn.close()


async def _set_job_status(job_id: str, status: str, reason: str | None = None) -> None:
    conn = await asyncpg.connect(DB_URL)
    try:
        await conn.execute(
            "UPDATE engagement_jobs SET status=$2, paused_reason=$3 WHERE id=$1",
            job_id, status, reason,
        )
    finally:
        await conn.close()


# --- authz ------------------------------------------------------------------


async def test_engage_requires_operator(client, seeded):
    r = await client.post(
        f"/api/engagements/{seeded.acme.engagement_id}/engage",
        json={"kind": "recon"},
        headers=_auth(seeded.acme.client_token),
    )
    assert r.status_code == 403


async def test_engage_unauthenticated_is_401(client, seeded):
    r = await client.post(
        f"/api/engagements/{seeded.acme.engagement_id}/engage", json={"kind": "recon"}
    )
    assert r.status_code == 401


# --- the gate: no scope, no run ---------------------------------------------


async def test_engage_requires_active_scope(client, seeded):
    eng = await _new_engagement_without_scope(seeded.acme.org_id)
    r = await client.post(
        f"/api/engagements/{eng}/engage",
        json={"kind": "recon"},
        headers=_auth(seeded.acme.operator_token),
    )
    assert r.status_code == 409
    assert "no active authorized scope" in r.json()["detail"]


# --- happy path: queue + audit ----------------------------------------------


async def test_engage_queues_job_and_audits(client, seeded):
    eng = seeded.acme.engagement_id  # seed gave Acme an active scope
    r = await client.post(
        f"/api/engagements/{eng}/engage",
        json={"kind": "full", "run_exploit": True, "note": "kickoff"},
        headers=_auth(seeded.acme.operator_token),
    )
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["status"] == "queued"
    assert job["kind"] == "full" and job["run_exploit"] is True

    # listed under the engagement
    jobs = (await client.get(f"/api/engagements/{eng}/jobs", headers=_auth(seeded.acme.operator_token))).json()
    assert [j["id"] for j in jobs] == [job["id"]]

    # audited as an allow
    audit = (await client.get("/api/audit", headers=_auth(seeded.acme.operator_token))).json()
    rows = [a for a in audit if a["action"] == "engage.request"]
    assert rows and rows[0]["decision"] == "allow"


async def test_engage_one_live_job_per_engagement(client, seeded):
    eng = seeded.acme.engagement_id
    first = await client.post(
        f"/api/engagements/{eng}/engage", json={"kind": "recon"},
        headers=_auth(seeded.acme.operator_token),
    )
    assert first.status_code == 201
    second = await client.post(
        f"/api/engagements/{eng}/engage", json={"kind": "recon"},
        headers=_auth(seeded.acme.operator_token),
    )
    assert second.status_code == 409


# --- tenant isolation -------------------------------------------------------


async def test_engage_cross_tenant_is_404(client, seeded):
    # Acme operator aims engage at Globex's engagement -> RLS hides it -> 404.
    r = await client.post(
        f"/api/engagements/{seeded.globex.engagement_id}/engage",
        json={"kind": "recon"},
        headers=_auth(seeded.acme.operator_token),
    )
    assert r.status_code == 404


async def test_job_get_is_operator_only(client, seeded):
    eng = seeded.acme.engagement_id
    job = (await client.post(
        f"/api/engagements/{eng}/engage", json={"kind": "recon"},
        headers=_auth(seeded.acme.operator_token),
    )).json()
    # operator can read it; a client cannot reach the operator-only route.
    assert (await client.get(f"/api/jobs/{job['id']}", headers=_auth(seeded.acme.operator_token))).status_code == 200
    assert (await client.get(f"/api/jobs/{job['id']}", headers=_auth(seeded.acme.client_token))).status_code == 403


# --- approve state machine --------------------------------------------------


async def test_approve_only_when_paused(client, seeded):
    eng = seeded.acme.engagement_id
    job = (await client.post(
        f"/api/engagements/{eng}/engage", json={"kind": "full", "run_exploit": True},
        headers=_auth(seeded.acme.operator_token),
    )).json()
    # queued job is not awaiting approval -> 409
    r = await client.post(f"/api/jobs/{job['id']}/approve", headers=_auth(seeded.acme.operator_token))
    assert r.status_code == 409

    # simulate the agent pausing on a critical finding, then approve -> 200
    await _set_job_status(job["id"], "paused_approval", "Critical: unauth admin access on /admin")
    ok = await client.post(f"/api/jobs/{job['id']}/approve", headers=_auth(seeded.acme.operator_token))
    assert ok.status_code == 200 and ok.json()["status"] == "approved"

    audit = (await client.get("/api/audit", headers=_auth(seeded.acme.operator_token))).json()
    assert any(a["action"] == "engage.approve" for a in audit)
