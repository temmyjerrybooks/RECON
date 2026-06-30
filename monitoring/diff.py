"""The diff / liveness engine.

`reconcile(run, observed)` runs after a collection completes and emits NEW /
CHANGED / REMOVED change events, maintaining `is_live`. Liveness is run-driven:

  * NEW       — an asset created by this run (first time ever seen).
  * CHANGED   — a re-observed asset whose MATERIAL attributes differ from the
                prior observation (semantic-aware; volatile keys ignored).
  * REAPPEARED— a not-live asset observed again -> back to live (a CHANGED).
  * REMOVED   — only on a SUCCESSFUL run by a PRESENCE-attesting source: an asset
                that source previously covered but did not re-observe, AND which no
                presence-attesting source's latest successful run still observes,
                flips live -> not-live. A failed run touches nothing (a source
                outage can't fake a disappearance); a historical/append-only source
                (CT, archives) gets no liveness vote at all (asset_graph.sources).
"""
from __future__ import annotations

from dataclasses import dataclass

from asset_graph import AssetKind, attests_presence
from asset_graph.store import AssetStore

from .models import (
    ChangeEvent,
    ChangeType,
    CollectionRun,
    RunStatus,
    default_signal,
    material_diff,
)


@dataclass
class ObservedAsset:
    """One asset touched by a collection run (built from the ingest results)."""

    asset_id: str
    canonical_key: str
    kind: AssetKind
    source: str
    created: bool


def _kind_label(kind: AssetKind) -> str:
    return kind.value.replace("_", " ")


class DiffEngine:
    def __init__(self, store: AssetStore) -> None:
        self._store = store

    async def reconcile(
        self, run: CollectionRun, observed: list[ObservedAsset]
    ) -> list[ChangeEvent]:
        events: list[ChangeEvent] = []
        observed_ids = {o.asset_id for o in observed}

        # ---- NEW: assets created by this run ---------------------------------
        for o in observed:
            if o.created:
                events.append(
                    await self._emit(
                        run,
                        ChangeType.NEW,
                        f"New {_kind_label(o.kind)} appeared",
                        o.canonical_key,
                        o.source,
                        o.asset_id,
                        {"kind": o.kind.value},
                    )
                )

        # ---- CHANGED + REAPPEARED: re-observed assets ------------------------
        for o in observed:
            if o.created:
                continue
            recent = await self._store.recent_observations(o.asset_id, limit=2)
            if len(recent) >= 2:
                diff = material_diff(o.kind, recent[1]["attributes"], recent[0]["attributes"])
                if diff:
                    events.append(
                        await self._emit(
                            run,
                            ChangeType.CHANGED,
                            f"{', '.join(sorted(diff))} changed on {o.canonical_key}",
                            o.canonical_key,
                            o.source,
                            o.asset_id,
                            {"changed": {k: {"from": v[0], "to": v[1]} for k, v in diff.items()}},
                        )
                    )
            asset = await self._store.get_asset(o.asset_id)
            if not asset.is_live:
                await self._store.set_asset_live(o.asset_id, True)
                events.append(
                    await self._emit(
                        run,
                        ChangeType.CHANGED,
                        f"Asset reappeared: {o.canonical_key}",
                        o.canonical_key,
                        o.source,
                        o.asset_id,
                        {"reappeared": True},
                    )
                )

        # ---- REMOVED: covered-but-missed, only on a successful run -----------
        # Liveness is the province of PRESENCE-attesting sources only. A historical
        # / append-only source (CT, web archives) "missing" an asset is not evidence
        # of absence — crt.sh returns logged certs forever — so it never drives a
        # REMOVED. (The veto side is filtered symmetrically in the store.)
        if run.status is RunStatus.SUCCESS and attests_presence(run.source):
            covered = await self._store.assets_covered_by_source(
                run.organization_id, run.source, run.scope
            )
            for aid, kind, key in covered:
                if aid in observed_ids:
                    continue  # re-observed this run
                still_seen = await self._store.observed_in_latest_successful_runs(
                    run.organization_id, aid
                )
                if still_seen:
                    continue  # another source's latest successful run still sees it
                asset = await self._store.get_asset(aid)
                if asset.is_live:
                    await self._store.set_asset_live(aid, False)
                    events.append(
                        await self._emit(
                            run,
                            ChangeType.REMOVED,
                            f"{key} stopped being observed — marked not-live",
                            key,
                            run.source,
                            aid,
                            {"kind": kind.value},
                        )
                    )

        return events

    async def _emit(
        self,
        run: CollectionRun,
        change_type: ChangeType,
        title: str,
        asset: str,
        source: str,
        asset_id: str,
        detail: dict,
    ) -> ChangeEvent:
        event = ChangeEvent(
            organization_id=run.organization_id,
            change_type=change_type,
            title=title,
            asset=asset,
            source=source,
            signal=default_signal(change_type),
            asset_id=asset_id,
            engagement_id=run.engagement_id,
            run_id=run.id,
            detail=detail,
        )
        await self._store.record_change_event(event)
        return event
