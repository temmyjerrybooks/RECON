"""Intel types.

THE WALL (read §"intel" in the build brief): everything in this package produces
TRIAGE SIGNALS — ranked, explainable HYPOTHESES for the operator to investigate.
A `ScoredSignal` is NEVER a finding and never asserts a vulnerability exists. A
confirmed vulnerability only comes into being after Phase 6/7 validation. So no
type here maps to a finding, and CVE correlation emits hypotheses worded as such,
each carrying a confidence and the evidence it rests on.

Inputs to scoring are deliberately small read-only PROJECTIONS (`AssetView`,
`ChangeView`) rather than store objects, so the scorers stay pure and testable and
intel never reaches into persistence internals.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from asset_graph import AssetKind


class SignalClass(str, Enum):
    """Triage urgency band (mirrors the portal ScoreClass / theme colors)."""

    CRIT = "crit"
    HIGH = "high"
    MED = "med"
    LOW = "low"


# Score -> class thresholds. Single source of truth; deterministic.
def classify(score: int) -> SignalClass:
    if score >= 75:
        return SignalClass.CRIT
    if score >= 50:
        return SignalClass.HIGH
    if score >= 28:
        return SignalClass.MED
    return SignalClass.LOW


@dataclass(frozen=True)
class AssetView:
    """Read-only projection of an asset for scoring."""

    asset_id: str
    kind: AssetKind
    canonical_key: str
    attributes: dict[str, Any]
    first_seen: datetime
    last_seen: datetime
    is_live: bool


@dataclass(frozen=True)
class ChangeView:
    """Read-only projection of a change event for scoring."""

    change_type: str  # new | changed | removed
    asset: str
    source: str
    detail: dict[str, Any]
    at: datetime
    asset_id: Optional[str] = None


@dataclass(frozen=True)
class Factor:
    """One scoring contribution: deterministic id, points, and a reason fragment."""

    id: str
    points: int
    fragment: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ScoredSignal:
    """A ranked, explainable triage hypothesis. NOT a finding (see module doc)."""

    dedupe_key: str  # stable identity for idempotent upsert (survives re-scoring)
    score: int  # 0..100
    severity_class: SignalClass
    headline: str
    rationale: str  # deterministic, human-readable
    asset: str
    kind: str  # signal kind id, e.g. "fresh_surface" | "reappeared" | "cve_hypothesis"
    evidence: dict[str, Any] = field(default_factory=dict)
    asset_id: Optional[str] = None
    # Present for hypothesis signals (e.g. CVE-from-banner): how much to trust the
    # match. Absent (None) for direct observations like "this host is fresh".
    confidence: Optional[float] = None
