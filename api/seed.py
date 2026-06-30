"""Demo seed — two tenants with principals, scope, assets, findings, changes and
triage. Used by the security test (to prove isolation) and as a local-dev fixture
so the portal shows live data. Must run on a privileged connection that bypasses
RLS (the admin/superuser DSN), since it writes across tenants.

⚠ DEV-ONLY. The tokens minted here are for local development and tests, NOT for
production. Never run this against a production database; provision real
principals out of band. Phase 10 (hardening) adds a guard that refuses to seed
when RECON_ENVIRONMENT != 'dev'.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from typing import Any

from .security import generate_token, hash_password


@dataclass
class SeededTenant:
    org_id: str
    engagement_id: str
    operator_token: str | None
    client_token: str | None
    operator_email: str | None = None
    client_email: str | None = None


@dataclass
class SeedResult:
    acme: SeededTenant
    globex: SeededTenant
    demo_password: str = ""

    @property
    def org_ids(self) -> list[str]:
        return [self.acme.org_id, self.globex.org_id]


# DEV-ONLY demo login password: from env, else a random one printed by the seed
# script. Never a hardcoded constant.
_DEMO_PASSWORD = os.environ.get("RECON_SEED_PASSWORD") or secrets.token_urlsafe(12)


async def _mk_user(
    conn: Any, org_id: str, eng_id: str | None, role: str, name: str,
    email: str | None = None, password: str | None = None,
) -> str:
    issued = generate_token()
    await conn.execute(
        """
        INSERT INTO app_users (organization_id, engagement_id, role, display_name,
                               token_id, secret_sha256, email, password_hash)
        VALUES ($1, $2, $3::app_role, $4, $5, $6, $7, $8)
        """,
        org_id,
        eng_id,
        role,
        name,
        issued.token_id,
        issued.secret_sha256,
        email,
        hash_password(password) if password else None,
    )
    return issued.token


async def seed_demo(conn: Any) -> SeedResult:
    # ---- Tenant A: Acme (client pentest, RoE level 3) --------------------------
    acme = await conn.fetchval("INSERT INTO organizations (name) VALUES ('Acme Corp') RETURNING id")
    eng_a = await conn.fetchval(
        """
        INSERT INTO engagements (organization_id, kind, status, name, active_window, roe_level, roe_text)
        VALUES ($1, 'client_pentest', 'active', 'Acme Corp — Q3 External',
                tstzrange(now() - interval '1 day', now() + interval '13 days', '[)'),
                3, 'Aggressive · automated exploitation on · destructive off')
        RETURNING id
        """,
        acme,
    )
    sr_a = await conn.fetchval(
        "INSERT INTO scope_records (engagement_id, allowed_test_types) VALUES ($1, '{recon_active,web_owasp}') RETURNING id",
        eng_a,
    )
    for disp, mt, pat in [
        ("include", "domain_suffix", "*.acme.com"),
        ("include", "cidr", "203.0.113.0/24"),
        ("exclude", "domain_suffix", "payments.acme.com"),
    ]:
        await conn.execute(
            "INSERT INTO scope_targets (scope_record_id, disposition, match_type, pattern) VALUES ($1,$2::scope_disposition,$3::match_kind,$4)",
            sr_a,
            disp,
            mt,
            pat,
        )

    # Assets (some fresh within 7d, some older) — populate KPIs + time-series.
    for key, kind, days_ago, live in [
        ("api.acme.com", "subdomain", 16, True),
        ("vpn-new.acme.com", "subdomain", 1, True),
        ("203.0.113.42:8443", "service", 30, True),
        ("old.acme.com", "subdomain", 200, False),
    ]:
        await conn.execute(
            """
            INSERT INTO assets (organization_id, kind, canonical_key, first_seen, last_seen, confidence, is_live)
            VALUES ($1, $2::asset_kind, $3, now() - make_interval(days => $4), now(), 0.8, $5)
            """,
            acme,
            kind,
            key,
            days_ago,
            live,
        )

    for code, sev, title, asset, st in [
        ("F-2026-031", "Critical", "Unauthenticated admin panel access", "app.acme.com/admin", "validated"),
        ("F-2026-029", "High", "GitLab RCE — exploit confirmed", "203.0.113.42:8443", "validated"),
        ("F-2026-024", "Medium", "TLS 1.0 still enabled on edge", "203.0.113.42:8443", "triaged"),
        ("F-2026-019", "Low", "Verbose server header discloses version", "api.acme.com", "open"),
    ]:
        await conn.execute(
            "INSERT INTO findings (organization_id, engagement_id, code, severity, title, asset, status) VALUES ($1,$2,$3,$4,$5,$6,$7)",
            acme,
            eng_a,
            code,
            sev,
            title,
            asset,
            st,
        )

    for ct, title, asset, src, sig, mins in [
        ("new", "New subdomain appeared in CT logs", "vpn-new.acme.com", "certstream", 88, 6),
        ("new", "Admin login endpoint discovered", "app.acme.com/admin", "httpx", 81, 120),
        ("changed", "Service banner changed — version bump", "203.0.113.42:8443", "nmap", 46, 300),
        ("removed", "Host stopped resolving — marked not-live", "old.acme.com", "passivedns", 22, 2880),
    ]:
        await conn.execute(
            "INSERT INTO change_events (organization_id, engagement_id, change_type, title, asset, source, signal, at) VALUES ($1,$2,$3,$4,$5,$6,$7, now() - make_interval(mins => $8))",
            acme,
            eng_a,
            ct,
            title,
            asset,
            src,
            sig,
            mins,
        )

    for sig, cls, head, rat, asset in [
        (88, "crit", "Fresh VPN gateway, never assessed", "New subdomain on a sensitive keyword, surfaced minutes ago.", "vpn-new.acme.com"),
        (81, "high", "Exposed admin interface", "Login form on an in-scope endpoint, no rate-limiting observed.", "app.acme.com/admin"),
        (71, "med", "Self-managed GitLab on known-vuln version", "GitLab 16.8.1 correlates to several CVEs.", "203.0.113.42 · GitLab 16.8.1"),
    ]:
        await conn.execute(
            "INSERT INTO triage_signals (organization_id, engagement_id, signal, severity_class, headline, rationale, asset) VALUES ($1,$2,$3,$4,$5,$6,$7)",
            acme,
            eng_a,
            sig,
            cls,
            head,
            rat,
            asset,
        )

    op_a = await _mk_user(conn, acme, eng_a, "operator", "Lead Operator",
                          email="operator@acme.test", password=_DEMO_PASSWORD)
    cl_a = await _mk_user(conn, acme, eng_a, "client", "Acme Security",
                          email="client@acme.test", password=_DEMO_PASSWORD)

    # ---- Tenant B: Globex (bounty, RoE level 2) — the "other tenant" -----------
    globex = await conn.fetchval("INSERT INTO organizations (name) VALUES ('Globex') RETURNING id")
    eng_b = await conn.fetchval(
        """
        INSERT INTO engagements (organization_id, kind, status, name, active_window, roe_level, roe_text)
        VALUES ($1, 'bounty_program', 'active', 'Globex Public VDP',
                tstzrange(now(), NULL, '[)'), 2, 'Standard · automated validation on · destructive off')
        RETURNING id
        """,
        globex,
    )
    for key in ["www.globex.io", "portal.globex.io"]:
        await conn.execute(
            "INSERT INTO assets (organization_id, kind, canonical_key, confidence) VALUES ($1,'subdomain',$2,0.7)",
            globex,
            key,
        )
    cl_b = await _mk_user(conn, globex, eng_b, "client", "Globex Triage",
                          email="client@globex.test", password=_DEMO_PASSWORD)

    return SeedResult(
        acme=SeededTenant(str(acme), str(eng_a), op_a, cl_a,
                          operator_email="operator@acme.test", client_email="client@acme.test"),
        globex=SeededTenant(str(globex), str(eng_b), None, cl_b,
                            client_email="client@globex.test"),
        demo_password=_DEMO_PASSWORD,
    )


async def cleanup_demo(conn: Any, org_ids: list[str]) -> None:
    """Remove seeded rows in FK-safe order (admin/superuser connection)."""
    eng_ids = [
        str(r["id"])
        for r in await conn.fetch(
            "SELECT id FROM engagements WHERE organization_id = ANY($1::uuid[])", org_ids
        )
    ]
    asset_ids = [
        str(r["id"])
        for r in await conn.fetch(
            "SELECT id FROM assets WHERE organization_id = ANY($1::uuid[])", org_ids
        )
    ]
    await conn.execute(
        "DELETE FROM asset_edges WHERE src_asset_id = ANY($1::uuid[]) OR dst_asset_id = ANY($1::uuid[])",
        asset_ids,
    )
    await conn.execute("DELETE FROM asset_observations WHERE asset_id = ANY($1::uuid[])", asset_ids)
    for tbl in ("triage_signals", "change_events", "reports", "findings", "assets", "app_users"):
        await conn.execute(f"DELETE FROM {tbl} WHERE organization_id = ANY($1::uuid[])", org_ids)
    await conn.execute(
        "DELETE FROM scope_targets WHERE scope_record_id IN (SELECT id FROM scope_records WHERE engagement_id = ANY($1::uuid[]))",
        eng_ids,
    )
    await conn.execute("DELETE FROM scope_records WHERE engagement_id = ANY($1::uuid[])", eng_ids)
    await conn.execute("DELETE FROM authorization_sources WHERE engagement_id = ANY($1::uuid[])", eng_ids)
    # audit_log is append-only (the 001 trigger blocks per-row DELETE), but its rows
    # FK-reference engagements, so they must go before the engagement rows. For TEST
    # TEARDOWN ONLY, drop the seeded engagements' audit rows by momentarily disabling
    # the guard on this SUPERUSER cleanup connection. The app role can never do this
    # — the immutability guarantee in production is untouched.
    await conn.execute("ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_mutate")
    try:
        await conn.execute("DELETE FROM audit_log WHERE engagement_id = ANY($1::uuid[])", eng_ids)
    finally:
        await conn.execute("ALTER TABLE audit_log ENABLE TRIGGER audit_log_no_mutate")
    await conn.execute("DELETE FROM engagements WHERE organization_id = ANY($1::uuid[])", org_ids)
    await conn.execute("DELETE FROM organizations WHERE id = ANY($1::uuid[])", org_ids)
