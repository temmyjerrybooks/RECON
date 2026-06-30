"""Integration test for PostgresAssetStore against a real database.

Skips unless BOTH asyncpg is installed AND RECON_TEST_DATABASE_URL points at a
Postgres with db/001_core_schema.sql applied. Runs inside a transaction that is
rolled back, so it never pollutes the target database.

    RECON_TEST_DATABASE_URL=postgres://user:pass@localhost/recon_test \
        python -m pytest tests/asset_graph/test_postgres_store.py
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

asyncpg = pytest.importorskip("asyncpg")

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="RECON_TEST_DATABASE_URL not set")


async def test_postgres_dedup_rollup_and_edges():
    from asset_graph import (
        AssetGraphWriter,
        AssetKind,
        EdgeKind,
        EdgeObservation,
        Observation,
        PostgresAssetStore,
    )

    conn = await asyncpg.connect(DB_URL)
    tx = conn.transaction()
    await tx.start()
    try:
        org_id = await conn.fetchval(
            "INSERT INTO organizations (name) VALUES ('itest') RETURNING id"
        )
        writer = AssetGraphWriter(PostgresAssetStore(conn))
        at = datetime(2026, 6, 1, tzinfo=timezone.utc)

        def obs(**kw):
            base = dict(
                organization_id=str(org_id),
                kind=AssetKind.SUBDOMAIN,
                key="api.acme.com",
                source="crtsh",
                confidence=0.6,
                observed_at=at,
            )
            base.update(kw)
            return Observation(**base)

        r1 = await writer.upsert_observation(obs(source="crtsh"))
        r2 = await writer.upsert_observation(obs(source="shodan"))
        assert r1.asset_id == r2.asset_id  # ONE asset
        assert r1.asset_created and not r2.asset_created

        n_assets = await conn.fetchval(
            "SELECT count(*) FROM assets WHERE organization_id=$1", org_id
        )
        n_obs = await conn.fetchval(
            "SELECT count(*) FROM asset_observations WHERE asset_id=$1", r1.asset_id
        )
        assert n_assets == 1 and n_obs == 2  # one row, two observations

        asset = await PostgresAssetStore(conn).get_asset(r1.asset_id)
        assert abs(asset.confidence - 0.84) < 1e-6  # merged noisy-OR

        # edge: subdomain --resolves_to--> ip, idempotent on re-ingest
        edge = EdgeObservation(
            src=obs(),
            dst=obs(kind=AssetKind.IP, key="203.0.113.5"),
            kind=EdgeKind.RESOLVES_TO,
            source="dnsx",
        )
        e1 = await writer.upsert_edge(edge)
        e2 = await writer.upsert_edge(edge)
        assert e1.edge_id == e2.edge_id and not e2.edge_created
        n_edges = await conn.fetchval("SELECT count(*) FROM asset_edges")
        assert n_edges == 1
    finally:
        await tx.rollback()  # leave the DB exactly as we found it
        await conn.close()
