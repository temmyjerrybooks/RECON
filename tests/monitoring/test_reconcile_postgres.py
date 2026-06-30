"""Diff/liveness reconcile against real Postgres — proves the coverage and
run-driven-liveness SQL (assets_covered_by_source, observed_in_latest_successful_runs).
Skips without asyncpg + RECON_TEST_DATABASE_URL. Cleans up its own rows."""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

asyncpg = pytest.importorskip("asyncpg")

from asset_graph import AssetKind, Observation, PostgresAssetStore  # noqa: E402
from monitoring.collect import collect_and_reconcile  # noqa: E402
from recon.passive.base import CollectionContext, Collector  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


class _Fake(Collector):
    # Presence-attesting source so the run-driven REMOVED path is exercised
    # (historical sources get no liveness vote — asset_graph.sources).
    source = "passivedns"
    origin = "passivedns"

    def __init__(self):
        self.batch: list[Observation] = []

    async def collect(self, context):
        for o in self.batch:
            yield o


async def test_reconcile_new_then_removed_on_real_postgres():
    admin = await asyncpg.connect(DB_URL)
    conn = await asyncpg.connect(DB_URL)
    org = await admin.fetchval("INSERT INTO organizations (name) VALUES ('diff-test') RETURNING id")

    def obs(key: str) -> Observation:
        return Observation(
            organization_id=str(org),
            kind=AssetKind.SUBDOMAIN,
            key=key,
            source="passivedns",
            confidence=0.6,
            observed_at=datetime.now(timezone.utc),
        )

    try:
        store = PostgresAssetStore(conn)
        ctx = CollectionContext(organization_id=str(org), domains=["acme.com"], engagement_id=None)
        col = _Fake()

        col.batch = [obs("api.acme.com"), obs("vpn.acme.com")]
        await collect_and_reconcile(col, ctx, store)
        n_new = await admin.fetchval(
            "SELECT count(*) FROM change_events WHERE organization_id=$1 AND change_type='new'", org
        )
        assert n_new == 2

        # successful sweep that misses vpn -> REMOVED + not-live
        col.batch = [obs("api.acme.com")]
        await collect_and_reconcile(col, ctx, store)

        removed = await admin.fetch(
            "SELECT asset FROM change_events WHERE organization_id=$1 AND change_type='removed'", org
        )
        assert [r["asset"] for r in removed] == ["vpn.acme.com"]
        vpn_live = await admin.fetchval(
            "SELECT is_live FROM assets WHERE organization_id=$1 AND canonical_key='vpn.acme.com'", org
        )
        api_live = await admin.fetchval(
            "SELECT is_live FROM assets WHERE organization_id=$1 AND canonical_key='api.acme.com'", org
        )
        assert vpn_live is False and api_live is True
    finally:
        await admin.execute("DELETE FROM change_events WHERE organization_id=$1", org)
        await admin.execute(
            "DELETE FROM asset_observations WHERE asset_id IN (SELECT id FROM assets WHERE organization_id=$1)",
            org,
        )
        await admin.execute("DELETE FROM collection_runs WHERE organization_id=$1", org)
        await admin.execute("DELETE FROM assets WHERE organization_id=$1", org)
        await admin.execute("DELETE FROM organizations WHERE id=$1", org)
        await admin.close()
        await conn.close()
