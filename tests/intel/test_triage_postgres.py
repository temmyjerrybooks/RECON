"""Idempotent triage upsert against real Postgres — proves the
(organization_id, dedupe_key) upsert updates in place and preserves operator
status (migration 004). Skips without asyncpg + RECON_TEST_DATABASE_URL."""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")

from intel.triage import PostgresTriageStore, build_triage  # noqa: E402

from .conftest import NOW, av  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_triage_upsert_idempotent_and_preserves_status():
    conn = await asyncpg.connect(DB_URL)
    org = await conn.fetchval("INSERT INTO organizations (name) VALUES ('intel-test') RETURNING id")
    try:
        store = PostgresTriageStore(conn)
        signals = await build_triage([av("vpn.acme.com", asset_id=None, age_days=0.5)], now=NOW)
        assert signals, "expected at least one signal for a fresh sensitive host"

        for s in signals:
            await store.upsert(organization_id=str(org), engagement_id=None, signal=s)
        n1 = await conn.fetchval("SELECT count(*) FROM triage_signals WHERE organization_id=$1", org)
        assert n1 == len(signals)

        # operator advances the signal
        await conn.execute(
            "UPDATE triage_signals SET status='investigating' WHERE organization_id=$1", org
        )

        # re-score + re-upsert: no new rows, status preserved, score refreshed in place
        for s in signals:
            await store.upsert(organization_id=str(org), engagement_id=None, signal=s)
        n2 = await conn.fetchval("SELECT count(*) FROM triage_signals WHERE organization_id=$1", org)
        statuses = await conn.fetch("SELECT status FROM triage_signals WHERE organization_id=$1", org)
        assert n2 == n1  # idempotent — no churn
        assert all(r["status"] == "investigating" for r in statuses)
    finally:
        await conn.execute("DELETE FROM triage_signals WHERE organization_id=$1", org)
        await conn.execute("DELETE FROM organizations WHERE id=$1", org)
        await conn.close()
