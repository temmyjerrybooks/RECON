"""Drive a collector's observations into the asset-graph write path.

Every observation goes through `AssetGraphWriter.upsert_observation`, so dedup,
origin-aware confidence merge, and first_seen/last_seen rollups all apply. Re-running
a collector is idempotent on assets (the observation spine accumulates by design).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from asset_graph import AssetGraphWriter

from .base import CollectionContext, Collector


@dataclass
class CollectionResult:
    source: str
    observations: int = 0
    new_assets: int = 0
    updated_assets: int = 0
    asset_ids: set[str] = field(default_factory=set)


async def run_collector(
    collector: Collector, context: CollectionContext, writer: AssetGraphWriter
) -> CollectionResult:
    result = CollectionResult(source=collector.source)
    async for obs in collector.collect(context):
        res = await writer.upsert_observation(obs)
        result.observations += 1
        result.asset_ids.add(res.asset_id)
        if res.asset_created:
            result.new_assets += 1
        else:
            result.updated_assets += 1
    return result
