"""Asset-graph types.

Mirrors db/001_core_schema.sql SECTION B. Two layers:

  * INPUT types  — `Observation`, `EdgeObservation`: what a collector emits into
    the write path. An observation is an immutable fact ("source S saw X at T").
  * STATE types  — `Asset`, `Edge`: the derived current-state rollups the store
    maintains from the observation spine.

Keeping the input/state split explicit keeps the append-only invariant honest:
collectors only ever produce observations; current state is never authored
directly, only rolled up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AssetKind(str, Enum):
    """Mirror of the SQL `asset_kind` enum."""

    ORGANIZATION = "organization"
    DOMAIN = "domain"
    SUBDOMAIN = "subdomain"
    IP = "ip"
    CIDR = "cidr"
    HOST = "host"
    PORT = "port"
    SERVICE = "service"
    ENDPOINT = "endpoint"
    PARAMETER = "parameter"
    CERTIFICATE = "certificate"
    TECHNOLOGY = "technology"
    CLOUD_RESOURCE = "cloud_resource"
    EMAIL = "email"
    CREDENTIAL_LEAK_REF = "credential_leak_ref"


class EdgeKind(str, Enum):
    """Mirror of the SQL `edge_kind` enum."""

    OWNS = "owns"
    RESOLVES_TO = "resolves_to"
    HOSTS = "hosts"
    EXPOSES_PORT = "exposes_port"
    RUNS_SERVICE = "runs_service"
    SERVES_ENDPOINT = "serves_endpoint"
    HAS_PARAMETER = "has_parameter"
    COVERED_BY_CERT = "covered_by_cert"
    USES_TECHNOLOGY = "uses_technology"
    REDIRECTS_TO = "redirects_to"
    BELONGS_TO_ORG = "belongs_to_org"
    RELATED_TO = "related_to"


def _clamp01(value: float) -> float:
    return 0.0 if value < 0 else 1.0 if value > 1 else float(value)


@dataclass
class Observation:
    """One immutable "source S saw asset X at time T" fact, pre-canonicalization.

    `key` is the raw identity as the source reported it (e.g. "API.Example.com.",
    "203.0.113.5:443"); the write path canonicalizes it into the dedup key. The
    `attributes` bag is per-source detail (banners, cert SANs, tech versions).
    """

    organization_id: str
    kind: AssetKind
    key: str
    source: str
    confidence: float = 0.5
    attributes: dict[str, Any] = field(default_factory=dict)
    observed_at: datetime = field(default_factory=_utcnow)
    engagement_id: Optional[str] = None
    display_label: Optional[str] = None
    # Set by the monitoring runner so the diff loop knows which run produced this.
    run_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.source or not self.source.strip():
            raise ValueError("Observation.source is required (provenance)")
        if not self.key or not self.key.strip():
            raise ValueError("Observation.key is required")
        self.confidence = _clamp01(self.confidence)


@dataclass
class EdgeObservation:
    """An observed relationship between two assets.

    Carries a full `Observation` for each endpoint so the write path is
    self-contained: ingesting an edge guarantees both endpoint assets exist with
    proper provenance, then upserts the relationship between them.
    """

    src: Observation
    dst: Observation
    kind: EdgeKind
    source: str
    confidence: float = 0.5
    attributes: dict[str, Any] = field(default_factory=dict)
    observed_at: datetime = field(default_factory=_utcnow)
    engagement_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.source or not self.source.strip():
            raise ValueError("EdgeObservation.source is required (provenance)")
        self.confidence = _clamp01(self.confidence)


@dataclass
class Asset:
    """Derived current state of one asset (rollup of its observations)."""

    id: str
    organization_id: str
    kind: AssetKind
    canonical_key: str
    display_label: Optional[str]
    attributes: dict[str, Any]
    first_seen: datetime
    last_seen: datetime
    confidence: float
    is_live: bool


@dataclass
class Edge:
    """Derived current state of one relationship."""

    id: str
    src_asset_id: str
    dst_asset_id: str
    kind: EdgeKind
    attributes: dict[str, Any]
    first_seen: datetime
    last_seen: datetime
    is_live: bool


@dataclass(frozen=True)
class IngestResult:
    """Outcome of upserting one observation."""

    asset_id: str
    canonical_key: str
    asset_created: bool
    observation_id: int
    confidence: float


@dataclass(frozen=True)
class EdgeIngestResult:
    """Outcome of upserting one edge observation."""

    edge_id: str
    src: IngestResult
    dst: IngestResult
    edge_created: bool
