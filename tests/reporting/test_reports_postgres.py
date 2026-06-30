"""Report persistence against real Postgres — idempotent save on (engagement_id,
dedupe_key) (migration 007). Skips without asyncpg + RECON_TEST_DATABASE_URL."""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")

from reporting import PostgresReportStore, ReportGenerator  # noqa: E402

from .conftest import context, rf  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_report_save_idempotent_and_readable():
    conn = await asyncpg.connect(DB_URL)
    org = await conn.fetchval("INSERT INTO organizations (name) VALUES ('report-test') RETURNING id")
    eng = await conn.fetchval(
        """
        INSERT INTO engagements (organization_id, kind, status, name, active_window)
        VALUES ($1, 'client_pentest', 'active', 'rep', tstzrange(now(), NULL, '[)'))
        RETURNING id
        """,
        org,
    )
    try:
        ctx = context(engagement_id=str(eng))
        store = PostgresReportStore(conn)
        gen = ReportGenerator()

        rpt = gen.build(ctx, [rf("F-1"), rf("F-2", risk_score=68, risk_band="high")], dedupe_key="summary")
        code = await store.save(organization_id=str(org), engagement_id=str(eng), report=rpt)

        row = await conn.fetchrow(
            "SELECT code, finding_count, body, summary, severity_counts FROM reports WHERE engagement_id=$1",
            eng,
        )
        assert row["code"] == code
        assert row["finding_count"] == 2
        assert row["body"].startswith("# ")
        assert "Executive summary" in row["body"]

        # regenerate -> upsert in place, not a new row
        rpt2 = gen.build(ctx, [rf("F-1")], dedupe_key="summary")
        await store.save(organization_id=str(org), engagement_id=str(eng), report=rpt2)
        n = await conn.fetchval("SELECT count(*) FROM reports WHERE engagement_id=$1", eng)
        fc = await conn.fetchval("SELECT finding_count FROM reports WHERE engagement_id=$1", eng)
        assert n == 1 and fc == 1  # updated in place to the new finding count
    finally:
        await conn.execute("DELETE FROM reports WHERE engagement_id=$1", eng)
        await conn.execute("DELETE FROM engagements WHERE id=$1", eng)
        await conn.execute("DELETE FROM organizations WHERE id=$1", org)
        await conn.close()
