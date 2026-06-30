"""Periodic re-collection driver.

`sweep_engagement` is the testable core: run each passive collector for an
engagement as a recorded run + reconcile. The arq cron wiring (lazy import, needs
Redis) schedules it per engagement on an interval — re-running is idempotent on
assets, and the diff loop surfaces what changed since last sweep.
"""
from __future__ import annotations

from asset_graph.store import AssetStore
from recon.passive import CertificateTransparencyCollector
from recon.passive.base import CollectionContext, Collector

from .collect import ReconcileResult, collect_and_reconcile

# Passive sweeps are cheap and public-data-only; a few times a day is plenty.
DEFAULT_INTERVAL_MINUTES = 360


def default_collectors() -> list[Collector]:
    """The passive collectors a sweep runs. Add new collectors here."""
    return [CertificateTransparencyCollector()]


async def sweep_engagement(
    store: AssetStore,
    context: CollectionContext,
    collectors: list[Collector] | None = None,
) -> list[ReconcileResult]:
    results: list[ReconcileResult] = []
    for collector in collectors or default_collectors():
        results.append(await collect_and_reconcile(collector, context, store))
    return results


def make_worker_settings():  # pragma: no cover - requires arq + Redis at runtime
    """Build an arq WorkerSettings with a cron sweep. Imported lazily so this
    module loads without arq installed."""
    from arq import cron  # noqa: F401

    raise NotImplementedError(
        "Wire arq cron here: enumerate active engagements from the DB pool and call "
        "sweep_engagement for each on DEFAULT_INTERVAL_MINUTES. Needs Redis + a DB "
        "pool in the worker ctx (Phase 10 ops)."
    )
