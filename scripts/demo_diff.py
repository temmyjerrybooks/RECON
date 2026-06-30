"""Demo the diff/liveness loop end-to-end against the live DB.

Run 1 discovers two subdomains (NEW). Run 2 is a SUCCESSFUL sweep that no longer
sees one of them -> that asset flips not-live and a REMOVED change event is
emitted, visible in the portal's Changes feed.

    RECON_DATABASE_URL=.. RECON_ORG_ID=.. RECON_ENGAGEMENT_ID=.. python scripts/demo_diff.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from typing import AsyncIterator

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_graph import AssetKind, Observation, PostgresAssetStore  # noqa: E402
from monitoring.collect import collect_and_reconcile  # noqa: E402
from recon.passive.base import CollectionContext, Collector  # noqa: E402


class DemoCollector(Collector):
    # Passive DNS is PRESENCE-attesting, so a miss is real evidence of absence and
    # drives REMOVED (a historical source like CT never would — asset_graph.sources).
    source = "passivedns"
    origin = "passivedns"

    def __init__(self, org: str, keys: list[str]) -> None:
        self._org = org
        self._keys = keys

    async def collect(self, context: CollectionContext) -> AsyncIterator[Observation]:
        for key in self._keys:
            yield Observation(
                organization_id=self._org,
                kind=AssetKind.SUBDOMAIN,
                key=key,
                source="passivedns",
                confidence=0.6,
                engagement_id=context.engagement_id,
            )


async def main() -> None:
    dsn = os.environ["RECON_DATABASE_URL"]
    org = os.environ["RECON_ORG_ID"]
    eng = os.environ.get("RECON_ENGAGEMENT_ID")
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        store = PostgresAssetStore(conn)
        ctx = CollectionContext(organization_id=org, domains=["acme.com"], engagement_id=eng)

        r1 = await collect_and_reconcile(DemoCollector(org, ["api.acme.com", "vpn.acme.com"]), ctx, store)
        print(f"run 1: observed={r1.observed} events={[ (e.change_type.value, e.asset) for e in r1.events ]}")

        r2 = await collect_and_reconcile(DemoCollector(org, ["api.acme.com"]), ctx, store)
        print(f"run 2: observed={r2.observed} events={[ (e.change_type.value, e.asset) for e in r2.events ]}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
