"""PostgresAuditSink writes to audit_log, and the log is APPEND-ONLY end-to-end:
the 001 trigger blocks UPDATE and DELETE even for a superuser. Everything runs in a
transaction that is rolled back, so the test leaves no rows. Skips without asyncpg
+ RECON_TEST_DATABASE_URL.
"""
from __future__ import annotations

import os

import pytest

asyncpg = pytest.importorskip("asyncpg")

from audit import PostgresAuditSink  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_audit_is_append_only_end_to_end():
    conn = await asyncpg.connect(DB_URL)
    tr = conn.transaction()
    await tr.start()
    try:
        sink = PostgresAuditSink(conn)
        await sink.record(
            actor="system:worker", engagement_id=None, action="active.dnsx.scope",
            target="api.acme.com", decision="allow", reason="authorized",
        )
        await sink.record(
            actor="system:worker", engagement_id=None, action="active.dnsx.scope",
            target="evil.example", decision="deny", reason="not within any inclusion",
        )
        n = await conn.fetchval(
            "SELECT count(*) FROM audit_log WHERE actor='system:worker' "
            "AND target IN ('api.acme.com','evil.example')"
        )
        assert n == 2  # both the allow and the deny were appended

        # UPDATE and DELETE must both be rejected by the append-only trigger.
        for op in (
            "UPDATE audit_log SET reason='tampered' WHERE target='evil.example'",
            "DELETE FROM audit_log WHERE target='evil.example'",
        ):
            sp = conn.transaction()
            await sp.start()
            raised = False
            try:
                await conn.execute(op)
            except asyncpg.PostgresError:
                raised = True
            finally:
                await sp.rollback()
            assert raised, f"append-only must block: {op}"
    finally:
        await tr.rollback()  # discard the test rows
        await conn.close()
