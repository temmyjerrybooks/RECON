"""Phase-9 live demo: exercise the new portal endpoints + the scope POST against
the real `recon` DB, through the actual API stack (RLS, role checks, the scope
adapter, the DB chokepoint).

Mints a TEMPORARY operator token for the existing Acme engagement, drives every
new endpoint in-process via httpx ASGITransport, posts a client-letter scope, and
proves the persisted canonical targets enforce correctly through is_in_scope().
Cleans up the temp token afterward.

    RECON_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/recon \
        python scripts/phase9_demo.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from api.main import create_app  # noqa: E402
from api.security import generate_token  # noqa: E402
from common.config import Settings  # noqa: E402


async def is_in_scope(conn, eng, target) -> bool:
    return await conn.fetchval("SELECT is_in_scope($1, $2)", eng, target)


async def main() -> None:
    dsn = os.environ.get("RECON_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/recon")
    admin = await asyncpg.connect(dsn)
    org = await admin.fetchval("SELECT id FROM organizations WHERE name='Acme Corp'")
    eng = await admin.fetchval(
        "SELECT id FROM engagements WHERE organization_id=$1 ORDER BY created_at LIMIT 1", org
    )
    issued = generate_token()
    user_id = await admin.fetchval(
        """
        INSERT INTO app_users (organization_id, engagement_id, role, display_name, token_id, secret_sha256)
        VALUES ($1, $2, 'operator', 'Phase9 Demo', $3, $4) RETURNING id
        """,
        org, eng, issued.token_id, issued.secret_sha256,
    )

    app = create_app(Settings(database_url=dsn, db_app_role="recon_app"))
    H = {"Authorization": f"Bearer {issued.token}"}
    try:
        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://t") as c:
                print("== read views (operator, live recon data) ==")
                for path in ("/api/assets?limit=5", "/api/findings", "/api/reports", "/api/audit?limit=3"):
                    r = await c.get(path, headers=H)
                    data = r.json()
                    print(f"  {path:28} -> {r.status_code}  {len(data)} row(s)")
                # show the top finding + first asset
                assets = (await c.get("/api/assets?limit=1", headers=H)).json()
                if assets:
                    a = assets[0]
                    print(f"    asset[0]: {a['canonical_key']} ({a['kind']}) sources={a['sources']} live={a['is_live']}")
                fnd = (await c.get("/api/findings?limit=1", headers=H)).json()
                if fnd:
                    f = fnd[0]
                    print(f"    finding[0]: {f['code']} {f['severity']} risk={f['risk_score']}/{f['risk_band']} :: {f['title']}")

                print("\n== reports detail (rendered body served) ==")
                reps = (await c.get("/api/reports", headers=H)).json()
                if reps:
                    rd = (await c.get(f"/api/reports/{reps[0]['id']}", headers=H)).json()
                    body = rd.get("body") or ""
                    print(f"  {rd['code']}: {rd['finding_count']} findings, body {len(body)} chars")

                print("\n== POST scope (client letter -> adapter -> persisted scope) ==")
                body = {
                    "source_kind": "client_letter",
                    "form": {
                        "in_scope": ["*.acme.com", "203.0.113.0/24"],
                        "out_of_scope": ["payments.acme.com"],
                        "allowed_test_types": ["recon_active", "web_owasp"],
                        "max_requests_per_minute": 120,
                    },
                    "roe_level": 3,
                    "roe_text": "Aggressive · automated exploitation on · destructive off",
                }
                r = await c.post(f"/api/engagements/{eng}/scope", json=body, headers=H)
                s = r.json()
                print(f"  POST -> {r.status_code}  includes={s['includes']} excludes={s['excludes']} roe={s['roe_level']}")

                print("\n== enforcement via the DB chokepoint is_in_scope() ==")
                for tgt, expect in [
                    ("api.acme.com", True),
                    ("203.0.113.42", True),
                    ("payments.acme.com", False),
                    ("evil.com", False),
                ]:
                    got = await is_in_scope(admin, str(eng), tgt)
                    mark = "OK " if got == expect else "!! "
                    print(f"  {mark}{tgt:22} -> {got}  (expected {expect})")

                audit = (await c.get("/api/audit?limit=5", headers=H)).json()
                scope_rows = [x for x in audit if x["action"] == "scope.update"]
                print(f"\n  audit: {len(scope_rows)} scope.update row(s); latest decision="
                      f"{scope_rows[0]['decision'] if scope_rows else '-'}")
    finally:
        await admin.execute("DELETE FROM app_users WHERE id=$1", user_id)
        await admin.close()
        print("\n(cleaned up temp operator token)")


if __name__ == "__main__":
    asyncio.run(main())
