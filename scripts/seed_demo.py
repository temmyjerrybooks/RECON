"""Seed the demo tenants and print bearer tokens for local dev.

Usage (admin/superuser DSN, schema 001+002 applied):
    RECON_SEED_DATABASE_URL=postgres://postgres@localhost/recon python scripts/seed_demo.py

Paste the operator token into portal/.env (VITE_DEV_TOKEN=…) to drive the portal
against live data, or hand the client token to a read-only client session.
"""
from __future__ import annotations

import asyncio
import os
import sys

# Allow running from the repo root without installing the package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.seed import seed_demo  # noqa: E402


async def main() -> None:
    dsn = os.environ.get("RECON_SEED_DATABASE_URL") or os.environ.get("RECON_DATABASE_URL")
    if not dsn:
        raise SystemExit("set RECON_SEED_DATABASE_URL (admin DSN) first")
    env = os.environ.get("RECON_ENVIRONMENT", "dev")
    if env != "dev":
        raise SystemExit(f"refusing to seed DEV demo data in environment '{env}' (set RECON_ENVIRONMENT=dev)")
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        r = await seed_demo(conn)
    finally:
        await conn.close()

    print("Seeded demo tenants.  [DEV-ONLY credentials - do not use in production]\n")
    print("  Login (email + password) — the real auth path:")
    print(f"    demo password (all 3): {r.demo_password}")
    print(f"    Acme operator  : {r.acme.operator_email}")
    print(f"    Acme client    : {r.acme.client_email}")
    print(f"    Globex client  : {r.globex.client_email}")
    print("\n  Dev bearer tokens (dev-only fallback; ignored when RECON_ENVIRONMENT!=dev):")
    print(f"    Acme operator token : {r.acme.operator_token}")
    print(f"    Acme client token   : {r.acme.client_token}")
    print(f"    Globex client token : {r.globex.client_token}")
    print(f"\n  Acme engagement id  : {r.acme.engagement_id}")
    print(f"  Globex engagement id: {r.globex.engagement_id}")


if __name__ == "__main__":
    asyncio.run(main())
