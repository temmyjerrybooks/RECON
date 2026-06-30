"""Phase-7 demo: risk-score the live engagement's validated findings.

Reads findings + joins asset liveness from the graph, scores + dedupes via the
real risk engine, and persists risk_* back onto the findings (Postgres). Prints the
ranked risks and the columns now queryable by the portal Findings view.

    RECON_DATABASE_URL=.. python scripts/score_risk.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scope_engine.matching import hostname_of  # noqa: E402
from risk import FindingView, PostgresRiskStore, RiskEngine  # noqa: E402
from testing import normalize_severity  # noqa: E402


def _attrs(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value or {}


async def main() -> None:
    dsn = os.environ["RECON_DATABASE_URL"]
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        org = await conn.fetchval("SELECT id FROM organizations WHERE name='Acme Corp'")
        eng = await conn.fetchval(
            "SELECT id FROM engagements WHERE organization_id=$1 ORDER BY created_at LIMIT 1", org
        )

        # asset liveness map (host -> is_live, first_seen) for exposure scoring
        assets = await conn.fetch(
            "SELECT canonical_key, is_live, first_seen FROM assets WHERE organization_id=$1", org
        )
        live = {hostname_of(a["canonical_key"]): (a["is_live"], a["first_seen"]) for a in assets}

        rows = await conn.fetch(
            "SELECT code, severity, title, asset, status, evidence FROM findings WHERE engagement_id=$1", eng
        )
        views = []
        for r in rows:
            host = hostname_of(r["asset"])
            is_live, first_seen = live.get(host, (True, None))
            views.append(
                FindingView(
                    code=r["code"],
                    severity=normalize_severity(r["severity"]),
                    title=r["title"],
                    asset=r["asset"],
                    status=r["status"],
                    evidence=_attrs(r["evidence"]),
                    is_live=is_live,
                    first_seen=first_seen,
                )
            )

        items = await RiskEngine(PostgresRiskStore(conn)).assess_and_persist(
            views, engagement_id=str(eng), now=datetime.now(timezone.utc)
        )

        print(f"scored {len(views)} findings -> {len(items)} deduped risks (ranked):")
        for it in items:
            occ = f" x{it.occurrences}" if it.occurrences > 1 else ""
            print(f"  [{it.band.value:>4}] {it.score:>3}  {it.code}  {it.title}  @ {it.asset}{occ}")
            print(f"        {it.rationale}")

        persisted = await conn.fetch(
            "SELECT code, risk_score, risk_band, occurrences FROM findings "
            "WHERE engagement_id=$1 ORDER BY risk_score DESC NULLS LAST", eng
        )
        print("\npersisted risk on findings (portal can now rank by this):")
        for p in persisted:
            print(f"  {p['code']}  risk={p['risk_score']} band={p['risk_band']} occ={p['occurrences']}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
