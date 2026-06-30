"""Ad-hoc CT-log collection into the asset graph (operator/dev tool).

    RECON_DATABASE_URL=... RECON_ORG_ID=... [RECON_ENGAGEMENT_ID=...] \
        python scripts/collect_ct.py example.com

Passive only: queries crt.sh for the given apex domain(s) and ingests the
resulting subdomains. Never contacts a discovered target.
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_graph import AssetGraphWriter, PostgresAssetStore  # noqa: E402
from recon.passive import (  # noqa: E402
    CertificateTransparencyCollector,
    CollectionContext,
    run_collector,
)


async def main() -> None:
    dsn = os.environ.get("RECON_DATABASE_URL")
    org = os.environ.get("RECON_ORG_ID")
    if not dsn or not org or len(sys.argv) < 2:
        raise SystemExit("usage: RECON_DATABASE_URL=.. RECON_ORG_ID=.. python scripts/collect_ct.py <domain> [<domain>...]")
    domains = sys.argv[1:]
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        writer = AssetGraphWriter(PostgresAssetStore(conn))
        collector = CertificateTransparencyCollector()
        ctx = CollectionContext(
            organization_id=org,
            domains=domains,
            engagement_id=os.environ.get("RECON_ENGAGEMENT_ID"),
        )
        res = await run_collector(collector, ctx, writer)
        print(
            f"[crtsh] domains={domains} observations={res.observations} "
            f"new_assets={res.new_assets} updated_assets={res.updated_assets}"
        )
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
