"""Idempotent finding upsert against real Postgres — proves the
(engagement_id, dedupe_key) upsert refreshes in place and preserves operator
lifecycle status (migration 005). Skips without asyncpg + RECON_TEST_DATABASE_URL.
"""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")

from testing import Finding, PostgresFindingStore, Severity, finding_code  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_finding_upsert_idempotent_and_preserves_status():
    conn = await asyncpg.connect(DB_URL)
    org = await conn.fetchval("INSERT INTO organizations (name) VALUES ('exp-test') RETURNING id")
    eng = await conn.fetchval(
        """
        INSERT INTO engagements (organization_id, kind, status, name, active_window)
        VALUES ($1, 'client_pentest', 'active', 'exp', tstzrange(now(), NULL, '[)'))
        RETURNING id
        """,
        org,
    )
    try:
        store = PostgresFindingStore(conn)
        dedupe = "nuclei:CVE-2024-0402:203.0.113.42:8443"
        f = Finding(
            code=finding_code(dedupe, year=2026),
            severity=Severity.CRITICAL,
            title="GitLab path traversal — confirmed",
            asset="203.0.113.42:8443",
            module="nuclei",
            evidence={"template_id": "CVE-2024-0402"},
            dedupe_key=dedupe,
        )
        await store.upsert(organization_id=str(org), engagement_id=str(eng), finding=f)
        n1 = await conn.fetchval("SELECT count(*) FROM findings WHERE engagement_id=$1", eng)
        st1 = await conn.fetchval("SELECT status FROM findings WHERE engagement_id=$1", eng)
        assert n1 == 1 and st1 == "validated"

        # operator advances lifecycle, then we re-validate (re-run) the same finding
        await conn.execute("UPDATE findings SET status='reported' WHERE engagement_id=$1", eng)
        await store.upsert(organization_id=str(org), engagement_id=str(eng), finding=f)
        n2 = await conn.fetchval("SELECT count(*) FROM findings WHERE engagement_id=$1", eng)
        st2 = await conn.fetchval("SELECT status FROM findings WHERE engagement_id=$1", eng)
        assert n2 == 1  # idempotent — no duplicate
        assert st2 == "reported"  # operator lifecycle preserved
    finally:
        await conn.execute("DELETE FROM findings WHERE engagement_id=$1", eng)
        await conn.execute("DELETE FROM engagements WHERE id=$1", eng)
        await conn.execute("DELETE FROM organizations WHERE id=$1", org)
        await conn.close()
