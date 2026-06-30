"""Engage router — the operator dispatches a GATED active-plane job, and approves
the pause-on-critical stops, from the portal.

Dispatching does NOT bypass the authorization binding:
  * a job is created ONLY for an engagement that already has an ACTIVE scope with
    at least one in-scope target (the persisted authorization record) — otherwise
    409. The control plane (portal) never contacts a target; it only records intent.
  * the active-plane agent re-checks scope + RoE per target (authorize_active_test)
    before any tool runs, and the egress backstop still applies.

The control plane owns job state; the agent reports status / findings / audit back.
Pause-on-critical: the agent sets status='paused_approval'; the operator approves
here (or cancels) to resume. All operator actions are audited (the legal shield).
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import require_csrf, require_operator, tenant_db
from ..schemas import EngageIn, JobOut
from ..security import Principal

router = APIRouter(prefix="/api", tags=["engage"])

# Statuses where a job is still "live" — only one such job per engagement at a time.
_LIVE = ("queued", "claimed", "running", "paused_approval", "approved")


def _iso(x: Any) -> Any:
    return x.isoformat() if x is not None else None


def _job_out(r: Any) -> JobOut:
    stats = r["stats"]
    if isinstance(stats, str):
        stats = json.loads(stats or "{}")
    return JobOut(
        id=str(r["id"]),
        engagement_id=str(r["engagement_id"]),
        kind=r["kind"],
        status=r["status"],
        run_exploit=r["run_exploit"],
        roe_level=r["roe_level"],
        requested_by=r["requested_by"],
        agent_id=r["agent_id"],
        paused_reason=r["paused_reason"],
        stats=stats or {},
        error=r["error"],
        created_at=_iso(r["created_at"]),
        updated_at=_iso(r["updated_at"]),
        started_at=_iso(r["started_at"]),
        finished_at=_iso(r["finished_at"]),
    )


@router.post(
    "/engagements/{engagement_id}/engage",
    response_model=JobOut,
    status_code=status.HTTP_201_CREATED,
)
async def engage(
    engagement_id: str,
    body: EngageIn,
    principal: Principal = Depends(require_operator),
    _csrf: None = Depends(require_csrf),
    conn=Depends(tenant_db),
) -> JobOut:
    eng = await conn.fetchrow(
        "SELECT id, name, roe_level FROM engagements WHERE id = $1", engagement_id
    )
    if eng is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "engagement not found or outside your scope")

    # GATE: an active authorized scope with >=1 inclusion must exist. No scope, no run.
    scope = await conn.fetchrow(
        """
        SELECT sr.id,
               count(st.*) FILTER (WHERE st.disposition = 'include') AS includes,
               count(st.*) FILTER (WHERE st.disposition = 'exclude') AS excludes
        FROM scope_records sr
        LEFT JOIN scope_targets st ON st.scope_record_id = sr.id
        WHERE sr.engagement_id = $1 AND sr.is_active
        GROUP BY sr.id
        """,
        engagement_id,
    )
    if scope is None or (scope["includes"] or 0) == 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "engagement has no active authorized scope — submit an authorization/scope "
            "before engaging",
        )

    # One live job per engagement (no concurrent runs against the same scope).
    busy = await conn.fetchval(
        "SELECT id FROM engagement_jobs WHERE engagement_id = $1 AND status = ANY($2::text[]) LIMIT 1",
        engagement_id,
        list(_LIVE),
    )
    if busy is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "an active job already exists for this engagement"
        )

    # Snapshot the in-scope targets for the agent (which re-derives + re-gates them).
    target_rows = await conn.fetch(
        """
        SELECT st.disposition::text AS disposition, st.match_type::text AS match_type, st.pattern
        FROM scope_targets st
        JOIN scope_records sr ON sr.id = st.scope_record_id
        WHERE sr.engagement_id = $1 AND sr.is_active
        ORDER BY st.disposition DESC, st.pattern
        """,
        engagement_id,
    )
    snapshot = {"targets": [dict(t) for t in target_rows]}

    row = await conn.fetchrow(
        """
        INSERT INTO engagement_jobs
            (organization_id, engagement_id, kind, status, requested_by,
             scope_snapshot, roe_level, run_exploit)
        VALUES ($1, $2, $3, 'queued', $4, $5::jsonb, $6, $7)
        RETURNING *
        """,
        principal.organization_id,
        engagement_id,
        body.kind,
        f"operator:{principal.user_id}",
        json.dumps(snapshot),
        eng["roe_level"],
        body.run_exploit,
    )

    await conn.execute(
        """
        INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason, detail)
        VALUES ($1, $2, 'engage.request', $3, 'allow', $4, $5::jsonb)
        """,
        f"operator:{principal.user_id}",
        engagement_id,
        eng["name"],
        f"queued {body.kind} job (run_exploit={body.run_exploit}); "
        f"{scope['includes']} include / {scope['excludes'] or 0} exclude target(s)",
        json.dumps(
            {
                "job_id": str(row["id"]),
                "kind": body.kind,
                "run_exploit": body.run_exploit,
                "note": body.note,
            }
        ),
    )
    return _job_out(row)


@router.get("/engagements/{engagement_id}/jobs", response_model=list[JobOut])
async def list_jobs(
    engagement_id: str, _=Depends(require_operator), conn=Depends(tenant_db)
) -> list[JobOut]:
    rows = await conn.fetch(
        "SELECT * FROM engagement_jobs WHERE engagement_id = $1 ORDER BY created_at DESC",
        engagement_id,
    )
    return [_job_out(r) for r in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
async def get_job(job_id: str, _=Depends(require_operator), conn=Depends(tenant_db)) -> JobOut:
    r = await conn.fetchrow("SELECT * FROM engagement_jobs WHERE id = $1", job_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found or outside your scope")
    return _job_out(r)


@router.post("/jobs/{job_id}/approve", response_model=JobOut)
async def approve_job(
    job_id: str,
    principal: Principal = Depends(require_operator),
    _csrf: None = Depends(require_csrf),
    conn=Depends(tenant_db),
) -> JobOut:
    """Operator go-ahead for a job paused on a high/critical finding. Only valid when
    the job is awaiting approval; flips it to 'approved' so the agent resumes."""
    r = await conn.fetchrow("SELECT * FROM engagement_jobs WHERE id = $1", job_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found or outside your scope")
    if r["status"] != "paused_approval":
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"job is not awaiting approval (status={r['status']})"
        )
    upd = await conn.fetchrow(
        "UPDATE engagement_jobs SET status = 'approved', paused_reason = NULL, updated_at = now() "
        "WHERE id = $1 RETURNING *",
        job_id,
    )
    await conn.execute(
        """
        INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason)
        VALUES ($1, $2, 'engage.approve', $3, 'allow', $4)
        """,
        f"operator:{principal.user_id}",
        r["engagement_id"],
        str(job_id),
        r["paused_reason"] or "operator approved continuation",
    )
    return _job_out(upd)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel_job(
    job_id: str,
    principal: Principal = Depends(require_operator),
    _csrf: None = Depends(require_csrf),
    conn=Depends(tenant_db),
) -> JobOut:
    r = await conn.fetchrow("SELECT * FROM engagement_jobs WHERE id = $1", job_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "job not found or outside your scope")
    if r["status"] in ("done", "failed", "canceled"):
        raise HTTPException(status.HTTP_409_CONFLICT, f"job already {r['status']}")
    upd = await conn.fetchrow(
        "UPDATE engagement_jobs SET status = 'canceled', updated_at = now(), finished_at = now() "
        "WHERE id = $1 RETURNING *",
        job_id,
    )
    await conn.execute(
        """
        INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason)
        VALUES ($1, $2, 'engage.cancel', $3, 'deny', 'operator canceled the job')
        """,
        f"operator:{principal.user_id}",
        r["engagement_id"],
        str(job_id),
    )
    return _job_out(upd)
