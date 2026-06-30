"""Overview data — KPIs, surface time-series, severity split, recent changes,
top triage. All queries run on an RLS-scoped connection, so a client only ever
sees its own tenant/engagement; triage is additionally operator-only.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from .._format import humanize_age, severity_rank
from ..deps import require_operator, tenant_db
from ..schemas import (
    ChangeEventOut,
    Kpi,
    OverviewKpis,
    SeveritySlice,
    SurfacePoint,
    TriageSignalOut,
)

router = APIRouter(prefix="/api", tags=["overview"])

_OPEN_FINDING_STATES = ("open", "triaged", "validated", "reported")


@router.get("/overview/kpis", response_model=OverviewKpis)
async def overview_kpis(conn=Depends(tenant_db)) -> OverviewKpis:
    row = await conn.fetchrow(
        """
        SELECT
          (SELECT count(*) FROM assets WHERE is_live)                          AS assets_tracked,
          (SELECT count(*) FROM assets WHERE first_seen >= now() - interval '7 days') AS new_7d,
          (SELECT count(*) FROM findings WHERE status = ANY($1))               AS open_findings,
          (SELECT count(*) FROM findings WHERE severity = 'Critical' AND status = ANY($1)) AS crit,
          (SELECT count(*) FROM engagements WHERE status = 'active')           AS active_eng
        """,
        list(_OPEN_FINDING_STATES),
    )
    new_7d = row["new_7d"] or 0
    crit = row["crit"] or 0
    return OverviewKpis(
        assets_tracked=Kpi(
            value=row["assets_tracked"] or 0,
            delta=f"+{new_7d}" if new_7d else None,
            up=True if new_7d else None,
        ),
        new_surface_7d=Kpi(value=new_7d),
        open_findings=Kpi(
            value=row["open_findings"] or 0,
            note=f"{crit} crit" if crit else None,
        ),
        active_engagements=Kpi(value=row["active_eng"] or 0),
    )


@router.get("/surface/timeseries", response_model=list[SurfacePoint])
async def surface_timeseries(conn=Depends(tenant_db)) -> list[SurfacePoint]:
    rows = await conn.fetch(
        """
        WITH weeks AS (
          SELECT n,
                 date_trunc('week', now()) - make_interval(weeks => (7 - n)) AS wk_start,
                 date_trunc('week', now()) - make_interval(weeks => (7 - n)) + interval '7 days' AS wk_end
          FROM generate_series(0, 7) AS n
        )
        SELECT n,
          (SELECT count(*) FROM assets a WHERE a.first_seen < wk_end)                          AS total,
          (SELECT count(*) FROM assets a WHERE a.first_seen >= wk_start AND a.first_seen < wk_end) AS new
        FROM weeks
        ORDER BY n
        """
    )
    out: list[SurfacePoint] = []
    for r in rows:
        n = r["n"]
        bucket = "Now" if n == 7 else f"W-{7 - n}"
        out.append(SurfacePoint(bucket=bucket, assets=r["total"] or 0, new=r["new"] or 0))
    return out


@router.get("/findings/severity-distribution", response_model=list[SeveritySlice])
async def severity_distribution(conn=Depends(tenant_db)) -> list[SeveritySlice]:
    rows = await conn.fetch(
        "SELECT severity, count(*) AS c FROM findings WHERE status = ANY($1) GROUP BY severity",
        list(_OPEN_FINDING_STATES),
    )
    slices = [SeveritySlice(severity=r["severity"], count=r["c"]) for r in rows]
    slices.sort(key=lambda s: severity_rank(s.severity))
    return slices


@router.get("/changes", response_model=list[ChangeEventOut])
async def recent_changes(
    conn=Depends(tenant_db),
    limit: int = Query(default=20, ge=1, le=100),
    type: str | None = Query(default=None, pattern="^(new|changed|removed)$"),
) -> list[ChangeEventOut]:
    rows = await conn.fetch(
        """
        SELECT id, change_type, title, asset, source, signal, at
        FROM change_events
        WHERE ($2::text IS NULL OR change_type = $2)
        ORDER BY at DESC
        LIMIT $1
        """,
        limit,
        type,
    )
    return [
        ChangeEventOut(
            id=str(r["id"]),
            type=r["change_type"],
            title=r["title"],
            asset=r["asset"],
            source=r["source"],
            at=humanize_age(r["at"]),
            signal=r["signal"],
        )
        for r in rows
    ]


@router.get("/triage", response_model=list[TriageSignalOut])
async def triage_queue(
    _=Depends(require_operator),
    conn=Depends(tenant_db),
    limit: int = Query(default=25, ge=1, le=100),
) -> list[TriageSignalOut]:
    rows = await conn.fetch(
        """
        SELECT id, signal, severity_class, headline, rationale, asset,
               signal_kind, confidence, status, created_at, evidence
        FROM triage_signals
        WHERE status IN ('queued', 'investigating')
        ORDER BY signal DESC, created_at DESC
        LIMIT $1
        """,
        limit,
    )
    return [
        TriageSignalOut(
            id=str(r["id"]),
            signal=r["signal"],
            severity_class=r["severity_class"],
            headline=r["headline"],
            rationale=r["rationale"],
            asset=r["asset"],
            signal_kind=r["signal_kind"],
            confidence=float(r["confidence"]) if r["confidence"] is not None else None,
            status=r["status"],
            at=humanize_age(r["created_at"]),
            evidence=_as_dict(r["evidence"]),
        )
        for r in rows
    ]


def _as_dict(value: object) -> dict:
    """jsonb may arrive as a str (no codec registered) or already-parsed dict."""
    if isinstance(value, str):
        import json

        try:
            return json.loads(value)
        except ValueError:
            return {}
    return value or {}
