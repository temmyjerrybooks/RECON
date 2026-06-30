"""Risk persistence against real Postgres — assess_and_persist writes risk_* back
onto findings (migration 006), idempotently. Skips without asyncpg + RECON_TEST_DATABASE_URL.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

asyncpg = pytest.importorskip("asyncpg")

from risk import FindingView, PostgresRiskStore, RiskEngine, Severity  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


async def test_assess_and_persist_writes_risk_columns():
    conn = await asyncpg.connect(DB_URL)
    org = await conn.fetchval("INSERT INTO organizations (name) VALUES ('risk-test') RETURNING id")
    eng = await conn.fetchval(
        """
        INSERT INTO engagements (organization_id, kind, status, name, active_window)
        VALUES ($1, 'client_pentest', 'active', 'risk', tstzrange(now(), NULL, '[)'))
        RETURNING id
        """,
        org,
    )
    await conn.execute(
        """
        INSERT INTO findings (organization_id, engagement_id, code, severity, title, asset, status, validated, dedupe_key)
        VALUES ($1, $2, 'F-T-1', 'Critical', 'GitLab path traversal', '203.0.113.42:8443', 'validated', true, 'k1')
        """,
        org,
        eng,
    )
    try:
        view = FindingView(
            code="F-T-1",
            severity=Severity.CRITICAL,
            title="GitLab path traversal",
            asset="203.0.113.42:8443",
            status="validated",
            evidence={"template_id": "CVE-2024-0402"},
            is_live=True,
        )
        engine = RiskEngine(PostgresRiskStore(conn))
        await engine.assess_and_persist([view], engagement_id=str(eng), now=NOW)

        row = await conn.fetchrow(
            "SELECT risk_score, risk_band, risk_key, occurrences FROM findings WHERE engagement_id=$1 AND code='F-T-1'",
            eng,
        )
        assert row["risk_score"] is not None and row["risk_score"] >= 75
        assert row["risk_band"] == "crit"
        assert row["risk_key"] == "CVE-2024-0402@203.0.113.42"
        assert row["occurrences"] == 1

        # re-run is idempotent (same row updated in place)
        await engine.assess_and_persist([view], engagement_id=str(eng), now=NOW)
        n = await conn.fetchval("SELECT count(*) FROM findings WHERE engagement_id=$1", eng)
        assert n == 1
    finally:
        await conn.execute("DELETE FROM findings WHERE engagement_id=$1", eng)
        await conn.execute("DELETE FROM engagements WHERE id=$1", eng)
        await conn.execute("DELETE FROM organizations WHERE id=$1", org)
        await conn.close()
