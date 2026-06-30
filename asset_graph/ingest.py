"""The asset-graph write path.

`AssetGraphWriter` turns raw collector output (`Observation` / `EdgeObservation`)
into the living, append-only model. Every upsert:

  1. canonicalizes the identity into a stable dedup key,
  2. find-or-creates the ONE asset row for that key,
  3. appends an immutable observation (the temporal spine — never updated),
  4. recomputes the derived rollups from the spine: merged confidence across
     distinct sources, refreshed attribute bag, last_seen, is_live.

This is the only module that authors current state, and it does so purely as a
function of observations — so dedup, multi-source confidence, and the diff loop
(Phase 3) all fall out of one consistent model.

Idempotency contract (§9): re-running a collector creates NO duplicate asset or
edge rows. Observation rows DO accumulate by design — they are the immutable
history the diff loop compares across time.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from .canonicalize import canonicalize
from .confidence import merge_attributes, merge_source_confidences
from .models import (
    Edge,
    EdgeIngestResult,
    EdgeObservation,
    IngestResult,
    Observation,
)
from .store import AssetStore

# An asset re-observed within this horizon is considered live. The diff loop
# (Phase 3) is what flips stale assets to is_live=False and emits REMOVED; on
# ingest we always have a fresh observation, so freshly-ingested == live.
DEFAULT_LIVENESS_HORIZON = timedelta(days=30)


class AssetGraphWriter:
    def __init__(
        self,
        store: AssetStore,
        *,
        liveness_horizon: timedelta = DEFAULT_LIVENESS_HORIZON,
    ) -> None:
        self._store = store
        self._liveness_horizon = liveness_horizon

    async def upsert_observation(self, obs: Observation) -> IngestResult:
        """Ingest one observation; return what was created/merged."""
        key = canonicalize(obs.kind, obs.key)

        asset_id, created = await self._store.find_or_create_asset(
            organization_id=obs.organization_id,
            kind=obs.kind,
            canonical_key=key,
            observed_at=obs.observed_at,
            display_label=obs.display_label,
            attributes=obs.attributes,
            confidence=obs.confidence,
        )

        obs_id = await self._store.add_observation(
            asset_id=asset_id,
            engagement_id=obs.engagement_id,
            source=obs.source,
            observed_at=obs.observed_at,
            attributes=obs.attributes,
            confidence=obs.confidence,
            run_id=obs.run_id,
        )

        # Recompute derived state from the (now committed) observation spine,
        # serialized per asset so two simultaneous observations can't lose an
        # update (the second writer sees the first's observation under the lock).
        async with self._store.atomic_asset(asset_id):
            per_source = await self._store.latest_confidence_per_source(asset_id)
            # Origin-aware merge: correlated sources (same origin) don't stack.
            merged_conf = merge_source_confidences(per_source)

            asset = await self._store.get_asset(asset_id)
            merged_attrs = merge_attributes(asset.attributes, obs.attributes)
            # Temporal bounds derived from the spine: first_seen never advances,
            # last_seen never regresses — correct even for out-of-order/backfilled obs.
            first_seen = min(asset.first_seen, obs.observed_at)
            last_seen = max(asset.last_seen, obs.observed_at)

            # NB: is_live is NOT set here. A new asset starts live at creation;
            # the monitoring/diff engine (run-driven) owns all later transitions.
            await self._store.update_asset_rollup(
                asset_id=asset_id,
                first_seen=first_seen,
                last_seen=last_seen,
                confidence=merged_conf,
                attributes=merged_attrs,
                display_label=obs.display_label,
            )

        return IngestResult(
            asset_id=asset_id,
            canonical_key=key,
            asset_created=created,
            observation_id=obs_id,
            confidence=merged_conf,
        )

    async def upsert_edge(self, edge: EdgeObservation) -> EdgeIngestResult:
        """Ingest a relationship: ensure both endpoints exist, then upsert the edge."""
        src_res = await self.upsert_observation(edge.src)
        dst_res = await self.upsert_observation(edge.dst)

        edge_id, created = await self._store.find_or_create_edge(
            src_asset_id=src_res.asset_id,
            dst_asset_id=dst_res.asset_id,
            kind=edge.kind,
            observed_at=edge.observed_at,
            attributes=edge.attributes,
        )

        current: Edge = await self._store.get_edge(edge_id)
        merged_attrs = merge_attributes(current.attributes, edge.attributes)
        first_seen = min(current.first_seen, edge.observed_at)
        last_seen = max(current.last_seen, edge.observed_at)

        await self._store.update_edge_rollup(
            edge_id=edge_id,
            first_seen=first_seen,
            last_seen=last_seen,
            attributes=merged_attrs,
            is_live=self._is_live(last_seen),
        )

        return EdgeIngestResult(
            edge_id=edge_id, src=src_res, dst=dst_res, edge_created=created
        )

    def _is_live(self, last_seen: datetime, *, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now(timezone.utc)
        return (now - _as_utc(last_seen)) <= self._liveness_horizon


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
