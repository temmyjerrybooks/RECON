"""Score the intel triage queue against LIVE engagement data.

Reads the asset graph + recent change events for an engagement, runs the Phase-4
scorers + CVE correlation, and UPSERTS the ranked hypotheses into triage_signals
(idempotent on dedupe_key — re-running refreshes scores in place, no churn).

THE WALL: this only ever writes triage HYPOTHESES, never findings.

    RECON_DATABASE_URL=.. [RECON_ORG_NAME='Acme Corp'] python scripts/score_intel.py

In production this runs as a worker step after each reconcile; here it's a CLI so
the operator (and this phase's live demo) can score on demand.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_graph import AssetKind  # noqa: E402
from intel import (  # noqa: E402
    AssetView,
    ChangeView,
    PostgresTriageStore,
    build_triage,
    default_cve_feed,
    persist_triage,
)


def _attrs(value: object) -> dict:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value or {}


async def main() -> None:
    dsn = os.environ["RECON_DATABASE_URL"]
    org_name = os.environ.get("RECON_ORG_NAME", "Acme Corp")
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        org = await conn.fetchval("SELECT id FROM organizations WHERE name = $1", org_name)
        if org is None:
            raise SystemExit(f"organization {org_name!r} not found")
        eng = await conn.fetchval(
            "SELECT id FROM engagements WHERE organization_id = $1 ORDER BY created_at LIMIT 1", org
        )

        # --- DEMO ENRICHMENT (demo-seed data only) -----------------------------
        # Active service detection (Phase 5) is what learns a version banner; the
        # passive seed has none, so for the demo we stamp a realistic banner on the
        # seeded service asset to exercise the CVE-hypothesis path end-to-end. This
        # is demo recon enrichment, NOT a finding.
        await conn.execute(
            """
            UPDATE assets
               SET attributes = attributes || '{"product":"gitlab","version":"16.8.1"}'::jsonb
             WHERE organization_id = $1 AND kind = 'service'
               AND NOT (attributes ? 'product')
            """,
            org,
        )

        rows = await conn.fetch(
            """
            SELECT id, kind, canonical_key, attributes, first_seen, last_seen, is_live
            FROM assets WHERE organization_id = $1
            """,
            org,
        )
        assets = [
            AssetView(
                asset_id=str(r["id"]),
                kind=AssetKind(r["kind"]),
                canonical_key=r["canonical_key"],
                attributes=_attrs(r["attributes"]),
                first_seen=r["first_seen"],
                last_seen=r["last_seen"],
                is_live=r["is_live"],
            )
            for r in rows
        ]

        change_rows = await conn.fetch(
            """
            SELECT change_type, asset, source, detail, at, asset_id
            FROM change_events WHERE organization_id = $1 AND change_type = 'changed'
            """,
            org,
        )
        changes = [
            ChangeView(
                change_type=r["change_type"],
                asset=r["asset"],
                source=r["source"],
                detail=_attrs(r["detail"]),
                at=r["at"],
                asset_id=str(r["asset_id"]) if r["asset_id"] else None,
            )
            for r in change_rows
        ]

        now = datetime.now(timezone.utc)
        signals = await build_triage(assets, changes, now=now, cve_feed=default_cve_feed())

        # Clear only the static pulled-forward seed rows (no dedupe_key); computed
        # rows are upserted idempotently and survive re-runs.
        await conn.execute(
            "DELETE FROM triage_signals WHERE organization_id = $1 AND dedupe_key IS NULL", org
        )
        store = PostgresTriageStore(conn)
        await persist_triage(store, organization_id=str(org), engagement_id=str(eng), signals=signals)

        print(f"scored {len(assets)} assets, {len(changes)} changes -> {len(signals)} signals:")
        for s in signals:
            conf = f" (conf {s.confidence:.2f})" if s.confidence is not None else ""
            print(f"  [{s.severity_class.value:>4}] {s.score:>3}  {s.kind:<16} {s.asset}{conf}")
            print(f"        {s.headline}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
