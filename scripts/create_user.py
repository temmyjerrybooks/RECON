"""Create or update a portal login user (admin script — usable in ANY environment).

Credentials come from env / args; the PASSWORD comes ONLY from an env var so it is
never in shell history or the repo. No hardcoded credentials anywhere.

    RECON_DATABASE_URL=postgresql://postgres:<pw>@host:5432/recon \
    RECON_NEW_USER_PASSWORD='a-strong-password' \
    python scripts/create_user.py --email lead@acme.com --role operator \
        --org "Acme Corp" [--engagement <uuid>] [--name "Lead Operator"]

The password is hashed with the platform KDF (scrypt) before storage; the plaintext
is never stored or logged. Re-running for an existing email UPDATES that user
(password reset / role change). Run with an admin/superuser DSN.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.security import generate_token, hash_password  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description="Create/update a portal login user.")
    ap.add_argument("--email", required=True)
    ap.add_argument("--role", required=True, choices=["operator", "client"])
    ap.add_argument("--name", default=None, help="display name (defaults to the email)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--org", help="organization name")
    g.add_argument("--org-id", help="organization id (uuid)")
    ap.add_argument("--engagement", default=None, help="engagement id (uuid); clients should set this")
    args = ap.parse_args()

    dsn = os.environ.get("RECON_DATABASE_URL")
    if not dsn:
        raise SystemExit("set RECON_DATABASE_URL (admin DSN)")
    password = os.environ.get("RECON_NEW_USER_PASSWORD")
    if not password:
        raise SystemExit("set RECON_NEW_USER_PASSWORD (the password is read ONLY from env)")

    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        if args.org_id:
            org_id = args.org_id
        else:
            org_id = await conn.fetchval("SELECT id FROM organizations WHERE name = $1", args.org)
            if org_id is None:
                raise SystemExit(f"organization not found: {args.org!r}")

        pw_hash = hash_password(password)
        name = args.name or args.email
        existing = await conn.fetchval(
            "SELECT id FROM app_users WHERE lower(email) = lower($1)", args.email
        )
        if existing:
            await conn.execute(
                """
                UPDATE app_users
                   SET password_hash = $2, role = $3::app_role, display_name = $4,
                       organization_id = $5, engagement_id = $6, is_active = true
                 WHERE id = $1
                """,
                existing, pw_hash, args.role, name, org_id, args.engagement,
            )
            action = "updated"
        else:
            issued = generate_token()  # token columns are NOT NULL; inert outside dev
            await conn.execute(
                """
                INSERT INTO app_users (organization_id, engagement_id, role, display_name,
                                       token_id, secret_sha256, email, password_hash)
                VALUES ($1, $2, $3::app_role, $4, $5, $6, $7, $8)
                """,
                org_id, args.engagement, args.role, name,
                issued.token_id, issued.secret_sha256, args.email, pw_hash,
            )
            action = "created"
        print(f"{action} {args.role} user {args.email} in org {org_id}"
              + (f", engagement {args.engagement}" if args.engagement else ""))
    finally:
        await conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
