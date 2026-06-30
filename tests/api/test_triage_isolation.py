"""Triage tenant-isolation at the RLS backstop (Phase 4 acceptance).

Operator-only access is covered in test_authz (client -> 403). This proves the
deeper property: even an OPERATOR sees only its OWN tenant's triage_signals — the
isolation is enforced by Postgres RLS, not just the route role check, so a crafted
query can't cross tenants. Skips without asyncpg + RECON_TEST_DATABASE_URL.
"""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")

from common.db import Database  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def _mk_signal(conn, org, asset):
    await conn.execute(
        """
        INSERT INTO triage_signals
            (organization_id, signal, severity_class, headline, rationale, asset)
        VALUES ($1, 50, 'high', 'h', 'r', $2)
        """,
        org,
        asset,
    )


async def test_triage_signals_are_org_isolated_under_rls():
    admin = await asyncpg.connect(DB_URL)
    org_a = await admin.fetchval("INSERT INTO organizations (name) VALUES ('tri-A') RETURNING id")
    org_b = await admin.fetchval("INSERT INTO organizations (name) VALUES ('tri-B') RETURNING id")
    await _mk_signal(admin, org_a, "a.example.com")
    await _mk_signal(admin, org_b, "b.example.com")
    await admin.close()

    db = Database(DB_URL, app_role="recon_app", min_size=1, max_size=2)
    await db.connect()
    try:
        # Operator scoped to org B sees ONLY org B's signal — never org A's.
        async with db.tenant_conn(org_id=str(org_b), role="operator", engagement_id=None) as conn:
            rows = await conn.fetch("SELECT asset, organization_id FROM triage_signals")
            assets = {r["asset"] for r in rows}
            assert "b.example.com" in assets
            assert "a.example.com" not in assets
            assert all(str(r["organization_id"]) == str(org_b) for r in rows)
    finally:
        await db.close()
        admin = await asyncpg.connect(DB_URL)
        await admin.execute(
            "DELETE FROM triage_signals WHERE organization_id = ANY($1::uuid[])", [org_a, org_b]
        )
        await admin.execute(
            "DELETE FROM organizations WHERE id = ANY($1::uuid[])", [org_a, org_b]
        )
        await admin.close()
