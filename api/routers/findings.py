"""Findings — confirmed, evidence-backed issues, risk-ranked (Phase 6/7 output).

Both roles read findings; RLS scopes them to the org and, for a client, to its
own engagement. Evidence is already redacted at write time (§1.C — no secrets in
the store), so it is safe to return. THE WALL: only validated findings live here;
hypotheses stay in the triage queue.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from .._format import humanize_age, jsonb_to_dict
from ..deps import tenant_db
from ..schemas import FindingOut

router = APIRouter(prefix="/api/findings", tags=["findings"])

_OPEN_STATES = ("open", "triaged", "validated", "reported")


@router.get("", response_model=list[FindingOut])
async def list_findings(
    conn=Depends(tenant_db),
    limit: int = Query(default=100, ge=1, le=500),
    severity: str | None = Query(default=None, pattern="^(Critical|High|Medium|Low|Info)$"),
    status: str | None = Query(default=None, pattern="^(open|triaged|validated|reported|resolved)$"),
    open_only: bool = Query(default=False),
) -> list[FindingOut]:
    rows = await conn.fetch(
        """
        SELECT id, code, severity, title, asset, status, module, validated,
               risk_score, risk_band, risk_rationale, occurrences, found_at,
               evidence, reproduction
        FROM findings
        WHERE ($2::text IS NULL OR severity = $2)
          AND ($3::text IS NULL OR status = $3)
          AND (NOT $4 OR status = ANY($5))
        ORDER BY risk_score DESC NULLS LAST, found_at DESC
        LIMIT $1
        """,
        limit,
        severity,
        status,
        open_only,
        list(_OPEN_STATES),
    )
    return [
        FindingOut(
            id=str(r["id"]),
            code=r["code"],
            severity=r["severity"],
            title=r["title"],
            asset=r["asset"] or "",
            status=r["status"],
            module=r["module"],
            validated=r["validated"],
            risk_score=r["risk_score"],
            risk_band=r["risk_band"],
            risk_rationale=r["risk_rationale"],
            occurrences=r["occurrences"] or 1,
            has_reproduction=bool(r["reproduction"]),
            found_at=humanize_age(r["found_at"]),
            evidence=jsonb_to_dict(r["evidence"]),
        )
        for r in rows
    ]
