"""Risk scoring — prioritize validated findings (Phase 7).

Turns Phase-6 findings into ranked, deduped, EXPLAINED risks: severity × exposure ×
asset-importance, with equivalent findings collapsed to one. Reads findings + asset
context; contacts nothing and invokes no gate (it's analysis, like intel/).
"""
from .dedup import group_risks, risk_key
from .engine import (
    InMemoryRiskStore,
    PostgresRiskStore,
    RiskEngine,
    RiskStore,
)
from .lifecycle import LifecycleState, can_transition, next_states
from .models import (
    FindingView,
    RiskBand,
    RiskItem,
    RiskScore,
    Severity,
    band_of,
)
from .scoring import score_finding

__all__ = [
    "FindingView",
    "RiskBand",
    "RiskItem",
    "RiskScore",
    "Severity",
    "band_of",
    "score_finding",
    "risk_key",
    "group_risks",
    "LifecycleState",
    "can_transition",
    "next_states",
    "RiskEngine",
    "RiskStore",
    "InMemoryRiskStore",
    "PostgresRiskStore",
]
