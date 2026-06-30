"""Reports — client/program-ready deliverables (Phase 8 output).

Both roles read reports; RLS scopes them to the org and a client to its own
engagement. The list returns metadata; the detail endpoint returns the rendered
Markdown body so the portal can preview/download it.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .._format import humanize_age, jsonb_to_dict
from ..deps import tenant_db
from ..schemas import ReportDetailOut, ReportSummaryOut

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _counts(value) -> dict[str, int]:
    raw = jsonb_to_dict(value)
    out: dict[str, int] = {}
    for k, v in raw.items():
        try:
            out[str(k)] = int(v)
        except (TypeError, ValueError):
            continue
    return out


@router.get("", response_model=list[ReportSummaryOut])
async def list_reports(
    conn=Depends(tenant_db),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ReportSummaryOut]:
    rows = await conn.fetch(
        """
        SELECT id, code, title, format, finding_count, summary, severity_counts,
               generated_at
        FROM reports
        ORDER BY generated_at DESC
        LIMIT $1
        """,
        limit,
    )
    return [
        ReportSummaryOut(
            id=str(r["id"]),
            code=r["code"],
            title=r["title"],
            format=r["format"],
            finding_count=r["finding_count"] or 0,
            summary=r["summary"],
            severity_counts=_counts(r["severity_counts"]),
            generated_at=humanize_age(r["generated_at"]),
        )
        for r in rows
    ]


@router.get("/{report_id}", response_model=ReportDetailOut)
async def get_report(report_id: str, conn=Depends(tenant_db)) -> ReportDetailOut:
    r = await conn.fetchrow(
        """
        SELECT id, code, title, format, finding_count, summary, severity_counts,
               generated_at, body, document_uri
        FROM reports
        WHERE id = $1
        """,
        report_id,
    )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "report not found or outside your scope")
    return ReportDetailOut(
        id=str(r["id"]),
        code=r["code"],
        title=r["title"],
        format=r["format"],
        finding_count=r["finding_count"] or 0,
        summary=r["summary"],
        severity_counts=_counts(r["severity_counts"]),
        generated_at=humanize_age(r["generated_at"]),
        body=r["body"],
        document_uri=r["document_uri"],
    )
