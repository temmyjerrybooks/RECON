"""Run a collector as a recorded collection RUN, then reconcile (diff/liveness).

This is the Phase-2 ingest wrapped in the Phase-3 run lifecycle:
  open run -> ingest (each observation stamped with run_id) -> finish run
  -> diff engine reconciles (NEW/CHANGED/REMOVED).

A failed collection finishes the run as 'failed' and does NOT reconcile, so a
source outage never drives liveness (no spurious REMOVED).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from asset_graph import AssetGraphWriter
from asset_graph.store import AssetStore
from recon.passive.base import CollectionContext, Collector

from .diff import DiffEngine, ObservedAsset
from .models import ChangeEvent, CollectionRun, RunStatus


@dataclass
class ReconcileResult:
    run_id: str
    source: str
    observed: int = 0
    new_assets: int = 0
    events: list[ChangeEvent] = field(default_factory=list)


def _apexes(domains: list[str]) -> list[str]:
    return [d.strip().lower().lstrip("*.").rstrip(".") for d in domains if d.strip()]


async def collect_and_reconcile(
    collector: Collector, context: CollectionContext, store: AssetStore
) -> ReconcileResult:
    writer = AssetGraphWriter(store)
    scope = _apexes(context.domains)
    run_id = await store.create_run(
        organization_id=context.organization_id,
        engagement_id=context.engagement_id,
        source=collector.source,
        scope=scope,
    )

    observed: list[ObservedAsset] = []
    try:
        async for obs in collector.collect(context):
            obs.run_id = run_id  # stamp the run that produced this observation
            res = await writer.upsert_observation(obs)
            observed.append(
                ObservedAsset(res.asset_id, res.canonical_key, obs.kind, obs.source, res.asset_created)
            )
    except Exception as exc:  # collector/source failure — do NOT reconcile.
        await store.finish_run(run_id, status="failed", observed_count=len(observed), error=str(exc))
        raise

    await store.finish_run(run_id, status="success", observed_count=len(observed))

    run = CollectionRun(
        id=run_id,
        organization_id=context.organization_id,
        source=collector.source,
        scope=scope,
        status=RunStatus.SUCCESS,
        engagement_id=context.engagement_id,
    )
    events = await DiffEngine(store).reconcile(run, observed)
    return ReconcileResult(
        run_id=run_id,
        source=collector.source,
        observed=len(observed),
        new_assets=sum(1 for o in observed if o.created),
        events=events,
    )
