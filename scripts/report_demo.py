"""Phase-8 demo: generate a client-ready report from the live Acme findings.

Reads the risk-scored findings, attaches an OPERATOR-AUTHORED reproduction to one of
them (to show it renders — repro is never auto-generated), builds the Markdown report,
persists it (Postgres, idempotent), writes it to acme_report.md, and prints a preview.

    RECON_DATABASE_URL=.. python scripts/report_demo.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reporting import PostgresReportStore, ReportContext, ReportFinding, ReportGenerator  # noqa: E402
from testing import normalize_severity  # noqa: E402

_OPERATOR_REPRO = {
    # operator-authored reproduction for the GitLab path-traversal finding
    "GitLab path traversal -> arbitrary file write": (
        "1. Authenticate to the GitLab instance at https://203.0.113.42:8443.\n"
        "2. Issue the crafted request captured in the evidence above (path-traversal "
        "sequence in the project import path).\n"
        "3. Confirm an attacker-controlled file is written outside the intended "
        "directory; the 200 response in the evidence corresponds to a successful write.\n"
        "_Validated non-destructively: write was to a benign canary path, then removed._"
    )
}


def _attrs(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return {}
    return v or {}


async def main() -> None:
    dsn = os.environ["RECON_DATABASE_URL"]
    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        org = await conn.fetchval("SELECT id FROM organizations WHERE name='Acme Corp'")
        eng = await conn.fetchrow(
            "SELECT id, name, roe_level FROM engagements WHERE organization_id=$1 ORDER BY created_at LIMIT 1",
            org,
        )

        # operator records reproduction for the path-traversal finding (their words)
        for title, repro in _OPERATOR_REPRO.items():
            await conn.execute(
                "UPDATE findings SET reproduction=$2 WHERE engagement_id=$1 AND title=$3",
                eng["id"], repro, title,
            )

        rows = await conn.fetch(
            """
            SELECT code, severity, title, asset, status, module, evidence, risk_score,
                   risk_band, risk_rationale, occurrences, reproduction
            FROM findings WHERE engagement_id=$1 AND validated
            ORDER BY risk_score DESC NULLS LAST
            """,
            eng["id"],
        )
        findings = [
            ReportFinding(
                code=r["code"],
                title=r["title"],
                severity=normalize_severity(r["severity"]),
                risk_score=r["risk_score"] or 0,
                risk_band=r["risk_band"] or "low",
                asset=r["asset"] or "",
                status=r["status"],
                module=r["module"] or "manual",
                evidence=_attrs(r["evidence"]),
                risk_rationale=r["risk_rationale"] or "",
                occurrences=r["occurrences"] or 1,
                reproduction=r["reproduction"],
            )
            for r in rows
        ]

        ctx = ReportContext(
            title="Acme Corp — External Penetration Test",
            client="Acme Corp",
            engagement_name=eng["name"],
            engagement_id=str(eng["id"]),
            window="20 Jun → 03 Jul 2026",
            authorization_source="client authorization letter",
            roe_level=eng["roe_level"],
            scope_summary="*.acme.com, 203.0.113.0/24 (payments.acme.com excluded)",
            generated_at=datetime.now(timezone.utc),
        )

        report = ReportGenerator().build(ctx, findings, dedupe_key="external-summary")
        code = await PostgresReportStore(conn).save(
            organization_id=str(org), engagement_id=str(eng["id"]), report=report
        )

        out_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "acme_report.md")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(report.body)

        print(f"generated {code}: {report.summary}")
        print(f"wrote {out_path} ({len(report.body)} bytes)\n")
        print("\n".join(report.body.splitlines()[:34]))
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
