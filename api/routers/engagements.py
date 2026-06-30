"""Engagements router.

  GET /api/engagements        — operator only (list management). RLS scopes to org.
  GET /api/engagements/{id}   — both roles, for the auth bar context. RLS ensures a
                                client can only read its own engagement; another
                                tenant's id simply 404s ("outside your scope").
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status

from .._format import kind_label, window_str
from ..deps import require_csrf, require_operator, tenant_db
from ..scope_persist import ScopeSubmissionError, parse_submission, persist_scope
from ..schemas import EngagementSummary, ScopeSubmissionIn, ScopeTargetOut
from ..security import Principal

router = APIRouter(prefix="/api/engagements", tags=["engagements"])


async def _summary(conn, row) -> EngagementSummary:
    eng_id = row["id"]
    counts = await conn.fetchrow(
        """
        SELECT
          count(*) FILTER (WHERE st.disposition = 'include') AS inc,
          count(*) FILTER (WHERE st.disposition = 'exclude') AS exc
        FROM scope_targets st
        JOIN scope_records sr ON sr.id = st.scope_record_id
        WHERE sr.engagement_id = $1 AND sr.is_active
        """,
        eng_id,
    )
    assets = await conn.fetchval("SELECT count(*) FROM assets")
    findings = await conn.fetchval(
        "SELECT count(*) FROM findings WHERE engagement_id = $1", eng_id
    )
    target_rows = await conn.fetch(
        """
        SELECT st.disposition::text AS disposition, st.match_type::text AS match_type, st.pattern
        FROM scope_targets st
        JOIN scope_records sr ON sr.id = st.scope_record_id
        WHERE sr.engagement_id = $1 AND sr.is_active
        ORDER BY st.disposition DESC, st.pattern
        """,
        eng_id,
    )
    return EngagementSummary(
        id=str(eng_id),
        name=row["name"],
        kind=kind_label(row["kind"]),
        status=row["status"],
        window=window_str(row["active_window"]),
        roe_level=row["roe_level"],
        roe_text=row["roe_text"] or "",
        includes=counts["inc"] or 0,
        excludes=counts["exc"] or 0,
        assets=assets or 0,
        findings=findings or 0,
        targets=[ScopeTargetOut(**dict(t)) for t in target_rows],
    )


@router.get("", response_model=list[EngagementSummary])
async def list_engagements(_=Depends(require_operator), conn=Depends(tenant_db)):
    rows = await conn.fetch(
        """
        SELECT id, name, kind::text AS kind, status::text AS status,
               active_window, roe_level, roe_text
        FROM engagements
        ORDER BY created_at DESC
        """
    )
    return [await _summary(conn, r) for r in rows]


@router.get("/{engagement_id}", response_model=EngagementSummary)
async def get_engagement(engagement_id: str, conn=Depends(tenant_db)):
    row = await conn.fetchrow(
        """
        SELECT id, name, kind::text AS kind, status::text AS status,
               active_window, roe_level, roe_text
        FROM engagements
        WHERE id = $1
        """,
        engagement_id,
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "engagement not found or outside your scope")
    return await _summary(conn, row)


@router.post("/{engagement_id}/scope", response_model=EngagementSummary)
async def set_scope(
    engagement_id: str,
    submission: ScopeSubmissionIn,
    principal: Principal = Depends(require_operator),
    _csrf: None = Depends(require_csrf),
    conn=Depends(tenant_db),
) -> EngagementSummary:
    """Post a client-letter form or bounty policy → adapter → canonical ScopeRecord
    → persisted scope that the gate enforces immediately. Operator-only; the
    engagement is taken from the URL so a scope can't be aimed elsewhere. The whole
    write is one RLS-scoped transaction: cross-tenant ids fail the WITH CHECK."""
    # The engagement must exist in the operator's org (RLS hides other tenants').
    eng = await conn.fetchrow(
        """
        SELECT id, name, kind::text AS kind, status::text AS status,
               active_window, roe_level, roe_text
        FROM engagements WHERE id = $1
        """,
        engagement_id,
    )
    if eng is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "engagement not found or outside your scope")

    try:
        record = parse_submission(submission.source_kind, submission.form, engagement_id)
    except ScopeSubmissionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"invalid scope: {exc}") from exc

    await persist_scope(
        conn, engagement_id=engagement_id, source_kind=submission.source_kind, record=record
    )

    # Audit the scope change — it is a consequential authorization decision (§1.C).
    # Append-only by trigger; the operator is the actor.
    await conn.execute(
        """
        INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason, detail)
        VALUES ($1, $2, 'scope.update', $3, 'allow', $4, $5::jsonb)
        """,
        f"operator:{principal.user_id}",
        engagement_id,
        eng["name"],
        f"scope replaced from {submission.source_kind}: "
        f"{len(record.includes)} include / {len(record.excludes)} exclude target(s)",
        json.dumps(
            {
                "source_kind": submission.source_kind,
                "includes": len(record.includes),
                "excludes": len(record.excludes),
            }
        ),
    )

    # Optionally set the engagement's RoE level/text in the same transaction.
    if submission.roe_level is not None or submission.roe_text is not None:
        await conn.execute(
            """
            UPDATE engagements
               SET roe_level = COALESCE($2, roe_level),
                   roe_text  = COALESCE($3, roe_text)
             WHERE id = $1
            """,
            engagement_id,
            submission.roe_level,
            submission.roe_text,
        )

    refreshed = await conn.fetchrow(
        """
        SELECT id, name, kind::text AS kind, status::text AS status,
               active_window, roe_level, roe_text
        FROM engagements WHERE id = $1
        """,
        engagement_id,
    )
    return await _summary(conn, refreshed)
