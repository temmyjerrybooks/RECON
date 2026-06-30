"""Audit log — the append-only record of every consequential decision (every
scope allow AND deny, every test launch, every report action). This is the
operator's evidence that each action was authorized (§1.C — the legal shield).

Operator-only: guarded by require_operator AND the migration-002 RLS read policy
(p_read requires app.current_role = 'operator' and the org's engagements). The
001 trigger guarantees nothing here was ever mutated, so it is admissible.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from .._format import humanize_age
from ..deps import require_operator, tenant_db
from ..schemas import AuditEntryOut

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=list[AuditEntryOut])
async def list_audit(
    _=Depends(require_operator),
    conn=Depends(tenant_db),
    limit: int = Query(default=100, ge=1, le=500),
    decision: str | None = Query(default=None, pattern="^(allow|deny)$"),
    action: str | None = Query(default=None, max_length=120),
) -> list[AuditEntryOut]:
    rows = await conn.fetch(
        """
        SELECT id, at, actor, action, target, decision, reason
        FROM audit_log
        WHERE ($2::text IS NULL OR decision = $2)
          AND ($3::text IS NULL OR action = $3)
        ORDER BY at DESC, id DESC
        LIMIT $1
        """,
        limit,
        decision,
        action,
    )
    return [
        AuditEntryOut(
            id=str(r["id"]),
            at=humanize_age(r["at"]),
            actor=r["actor"],
            action=r["action"],
            target=r["target"],
            decision=r["decision"],
            reason=r["reason"],
        )
        for r in rows
    ]
