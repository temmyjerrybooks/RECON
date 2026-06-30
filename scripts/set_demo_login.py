"""Attach email + password logins to the EXISTING seeded demo principals.

Migration 009 adds app_users.email / password_hash. Demo users seeded by an older
build (before 009) have NULL credentials and cannot log in. This idempotently sets
a login (email + scrypt password hash) on each demo principal, matched by
(organization name, role). It creates NO new rows — so, unlike re-running the
non-idempotent seed_demo, it never duplicates the demo tenants, and re-running is
safe.

The password comes ONLY from RECON_SEED_PASSWORD (never hardcoded, never logged).
Run with an admin/superuser DSN (RECON_SEED_DATABASE_URL or RECON_DATABASE_URL).
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.security import hash_password  # noqa: E402

# The three demo principals seed_demo creates, by (organization name, role, email).
_DEMO_LOGINS = [
    ("Acme Corp", "operator", "operator@acme.test"),
    ("Acme Corp", "client", "client@acme.test"),
    ("Globex", "client", "client@globex.test"),
]


async def main() -> int:
    dsn = os.environ.get("RECON_SEED_DATABASE_URL") or os.environ.get("RECON_DATABASE_URL")
    if not dsn:
        raise SystemExit("set RECON_SEED_DATABASE_URL (admin DSN)")
    password = os.environ.get("RECON_SEED_PASSWORD")
    if not password:
        raise SystemExit("set RECON_SEED_PASSWORD (read ONLY from env; never hardcoded)")

    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        pw_hash = hash_password(password)  # one hash; same demo password for all three
        for org_name, role, email in _DEMO_LOGINS:
            org_id = await conn.fetchval(
                "SELECT id FROM organizations WHERE name = $1", org_name
            )
            if org_id is None:
                print(f"  SKIP {email}: organization {org_name!r} not found")
                continue
            rows = await conn.fetch(
                "SELECT id FROM app_users WHERE organization_id = $1 AND role = $2::app_role",
                org_id,
                role,
            )
            if len(rows) != 1:
                print(
                    f"  WARN {email}: expected exactly one {role} in {org_name!r}, "
                    f"found {len(rows)} — applying to all"
                )
            for r in rows:
                await conn.execute(
                    "UPDATE app_users SET email = $2, password_hash = $3, is_active = true "
                    "WHERE id = $1",
                    r["id"],
                    email,
                    pw_hash,
                )
            print(f"  set login {email} ({role} @ {org_name}) on {len(rows)} user(s)")
    finally:
        await conn.close()
    print("done — demo logins attached (password from RECON_SEED_PASSWORD, not shown).")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
