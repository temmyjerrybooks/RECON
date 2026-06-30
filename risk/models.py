"""Risk types.

Risk scoring turns a validated finding into a prioritized, explainable RISK ITEM:
how much should the operator (and the client) care, given not just the raw severity
but WHERE it sits (exposure) and WHAT it sits on (asset importance). Like the intel
scorer, the rule is reproducible + explainable — same inputs ⇒ same score and the
same rationale string, so the findings queue and the report don't churn.

`FindingView` is a read-only projection (decouples risk from the findings store);
`RiskItem` is the scored, DEDUPED risk (equivalent findings collapsed into one).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from testing import Severity  # reuse the one severity enum across testing+risk


class RiskBand(str, Enum):
    CRIT = "crit"
    HIGH = "high"
    MED = "med"
    LOW = "low"


def band_of(score: int) -> RiskBand:
    if score >= 75:
        return RiskBand.CRIT
    if score >= 50:
        return RiskBand.HIGH
    if score >= 30:
        return RiskBand.MED
    return RiskBand.LOW


@dataclass(frozen=True)
class FindingView:
    """Read-only projection of a finding (+ its asset's exposure context) for scoring."""

    code: str
    severity: Severity
    title: str
    asset: str
    status: str
    evidence: dict[str, Any] = field(default_factory=dict)
    # Exposure context (joined from the asset graph by the caller):
    is_live: bool = True
    first_seen: Optional[datetime] = None
    asset_id: Optional[str] = None


@dataclass(frozen=True)
class RiskScore:
    score: int  # 0..100
    band: RiskBand
    rationale: str  # deterministic, human-readable
    factors: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class RiskItem:
    """One deduped risk: the highest-scoring representative of a group of equivalent
    findings, with the group size and the codes it subsumes."""

    risk_key: str
    code: str  # representative finding code
    severity: Severity
    band: RiskBand
    score: int
    title: str
    asset: str  # canonical host the risk sits on
    rationale: str
    status: str
    occurrences: int
    source_codes: list[str]
