"""Asset graph — append-only observation ingest and current-state rollups.

Public surface: the write path (`AssetGraphWriter`), the input/state types, and
the store backends. Collectors (Phase 2) depend only on this package.
"""
from .canonicalize import canonicalize
from .confidence import (
    SOURCE_ORIGINS,
    merge_attributes,
    merge_confidence,
    merge_source_confidences,
)
from .ingest import AssetGraphWriter
from .sources import (
    Attestation,
    attestation_of,
    attests_presence,
    presence_sources,
)
from .models import (
    Asset,
    AssetKind,
    Edge,
    EdgeIngestResult,
    EdgeKind,
    EdgeObservation,
    IngestResult,
    Observation,
)
from .store import AssetStore, InMemoryAssetStore, PostgresAssetStore

__all__ = [
    "AssetGraphWriter",
    "Asset",
    "AssetKind",
    "Edge",
    "EdgeKind",
    "EdgeObservation",
    "EdgeIngestResult",
    "IngestResult",
    "Observation",
    "AssetStore",
    "InMemoryAssetStore",
    "PostgresAssetStore",
    "canonicalize",
    "merge_confidence",
    "merge_source_confidences",
    "merge_attributes",
    "SOURCE_ORIGINS",
    "Attestation",
    "attestation_of",
    "attests_presence",
    "presence_sources",
]
