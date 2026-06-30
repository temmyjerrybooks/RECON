"""Concurrency: two collectors observing the SAME new asset at the same time must
produce ONE asset row, TWO observation rows, and a correctly MERGED confidence —
no lost update. Proven against real Postgres (two connections, true row locking).

Skips unless asyncpg is installed and RECON_TEST_DATABASE_URL points at a DB with
db/001_core_schema.sql applied. Cleans up its own rows.
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

import pytest

asyncpg = pytest.importorskip("asyncpg")

from asset_graph import AssetGraphWriter, AssetKind, Observation, PostgresAssetStore  # noqa: E402

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_concurrent_two_sources_one_asset_two_obs_merged_conf():
    admin = await asyncpg.connect(DB_URL)
    conn1 = await asyncpg.connect(DB_URL)
    conn2 = await asyncpg.connect(DB_URL)
    org = await admin.fetchval("INSERT INTO organizations (name) VALUES ('conc-test') RETURNING id")
    at = datetime(2026, 6, 1, tzinfo=timezone.utc)
    try:
        w1 = AssetGraphWriter(PostgresAssetStore(conn1))
        w2 = AssetGraphWriter(PostgresAssetStore(conn2))

        def obs(source: str) -> Observation:
            return Observation(
                organization_id=str(org),
                kind=AssetKind.SUBDOMAIN,
                key="race.acme.com",
                source=source,  # crtsh (origin ct) + shodan (origin shodan) => independent
                confidence=0.6,
                observed_at=at,
            )

        # Fire both at once.
        await asyncio.gather(
            w1.upsert_observation(obs("crtsh")),
            w2.upsert_observation(obs("shodan")),
        )

        n_assets = await admin.fetchval(
            "SELECT count(*) FROM assets WHERE organization_id=$1 AND canonical_key='race.acme.com'",
            org,
        )
        asset_id = await admin.fetchval(
            "SELECT id FROM assets WHERE organization_id=$1 AND canonical_key='race.acme.com'", org
        )
        n_obs = await admin.fetchval(
            "SELECT count(*) FROM asset_observations WHERE asset_id=$1", asset_id
        )
        conf = await admin.fetchval("SELECT confidence FROM assets WHERE id=$1", asset_id)

        assert n_assets == 1  # exactly one asset despite the race
        assert n_obs == 2  # both observations recorded
        assert abs(float(conf) - 0.84) < 1e-6  # merged, not lost (0.6 ⊕ 0.6)
    finally:
        await admin.execute(
            "DELETE FROM asset_observations WHERE asset_id IN (SELECT id FROM assets WHERE organization_id=$1)",
            org,
        )
        await admin.execute("DELETE FROM assets WHERE organization_id=$1", org)
        await admin.execute("DELETE FROM organizations WHERE id=$1", org)
        await admin.close()
        await conn1.close()
        await conn2.close()
