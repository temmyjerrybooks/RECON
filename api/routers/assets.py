"""Asset surface — the living, append-only model of authorized attack surface.

Both roles read it (RLS scopes assets to the org). Each asset carries its
distinct observation sources as provenance; the observation history endpoint
backs the per-asset drawer (every value, when it was seen, by which source).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .._format import humanize_age, jsonb_to_dict
from ..deps import tenant_db
from ..schemas import AssetOut, ObservationOut

router = APIRouter(prefix="/api/assets", tags=["assets"])


@router.get("", response_model=list[AssetOut])
async def list_assets(
    conn=Depends(tenant_db),
    limit: int = Query(default=100, ge=1, le=500),
    kind: str | None = Query(default=None),
    live: bool | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
) -> list[AssetOut]:
    rows = await conn.fetch(
        """
        SELECT a.id, a.kind::text AS kind, a.canonical_key, a.display_label,
               a.confidence, a.is_live, a.first_seen, a.last_seen, a.attributes,
               COALESCE(
                 (SELECT array_agg(DISTINCT o.source)
                    FROM asset_observations o WHERE o.asset_id = a.id),
                 '{}'
               ) AS sources
        FROM assets a
        WHERE ($2::text IS NULL OR a.kind::text = $2)
          AND ($3::boolean IS NULL OR a.is_live = $3)
          AND ($4::text IS NULL OR a.canonical_key ILIKE '%' || $4 || '%'
               OR a.display_label ILIKE '%' || $4 || '%')
        ORDER BY a.is_live DESC, a.last_seen DESC
        LIMIT $1
        """,
        limit,
        kind,
        live,
        q,
    )
    return [
        AssetOut(
            id=str(r["id"]),
            kind=r["kind"],
            canonical_key=r["canonical_key"],
            label=r["display_label"],
            confidence=float(r["confidence"]),
            is_live=r["is_live"],
            first_seen=humanize_age(r["first_seen"]),
            last_seen=humanize_age(r["last_seen"]),
            sources=sorted(r["sources"] or []),
            attributes=jsonb_to_dict(r["attributes"]),
        )
        for r in rows
    ]


@router.get("/{asset_id}/observations", response_model=list[ObservationOut])
async def asset_observations(
    asset_id: str,
    conn=Depends(tenant_db),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ObservationOut]:
    # RLS scopes assets to the org; an asset outside the tenant simply isn't found.
    exists = await conn.fetchval("SELECT 1 FROM assets WHERE id = $1", asset_id)
    if not exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "asset not found or outside your scope")
    rows = await conn.fetch(
        """
        SELECT source, observed_at, confidence, attributes
        FROM asset_observations
        WHERE asset_id = $1
        ORDER BY observed_at DESC
        LIMIT $2
        """,
        asset_id,
        limit,
    )
    return [
        ObservationOut(
            source=r["source"],
            observed_at=humanize_age(r["observed_at"]),
            confidence=float(r["confidence"]),
            attributes=jsonb_to_dict(r["attributes"]),
        )
        for r in rows
    ]
