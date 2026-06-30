"""Pydantic response models. Mirror portal/src/lib/types.ts — keep in sync."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Role = Literal["operator", "client"]
SeverityName = Literal["Critical", "High", "Medium", "Low", "Info"]
ChangeType = Literal["new", "changed", "removed"]
ScoreClass = Literal["crit", "high", "med", "low"]


class PrincipalOut(BaseModel):
    display_name: str
    role: Role
    organization_id: str
    engagement_id: Optional[str] = None


class LoginIn(BaseModel):
    email: str
    password: str


class SessionInfoOut(PrincipalOut):
    # Synchronizer CSRF token for the live session; the SPA sends it as the
    # X-CSRF-Token header on state-changing requests. Absent for the dev-token path.
    csrf_token: Optional[str] = None


class ScopeTargetOut(BaseModel):
    disposition: Literal["include", "exclude"]
    match_type: str
    pattern: str


class EngagementSummary(BaseModel):
    id: str
    name: str
    kind: str
    status: str
    window: str
    roe_level: int
    roe_text: str
    includes: int
    excludes: int
    assets: int
    findings: int
    targets: list[ScopeTargetOut] = []


class Kpi(BaseModel):
    value: int
    delta: Optional[str] = None
    up: Optional[bool] = None
    note: Optional[str] = None


class OverviewKpis(BaseModel):
    assets_tracked: Kpi
    new_surface_7d: Kpi
    open_findings: Kpi
    active_engagements: Kpi


class SurfacePoint(BaseModel):
    bucket: str
    assets: int
    new: int


class SeveritySlice(BaseModel):
    severity: SeverityName
    count: int


class ChangeEventOut(BaseModel):
    id: str
    type: ChangeType
    title: str
    asset: str
    source: str
    at: str
    signal: int


TriageStatus = Literal["queued", "investigating", "dismissed", "promoted"]


class TriageSignalOut(BaseModel):
    id: str
    signal: int
    severity_class: ScoreClass
    headline: str
    rationale: str
    asset: str
    # Phase-4 additive fields (older callers ignore them; the Triage view reads them).
    signal_kind: Optional[str] = None
    confidence: Optional[float] = None
    status: TriageStatus = "queued"
    at: Optional[str] = None  # humanized created_at
    evidence: dict[str, Any] = Field(default_factory=dict)


# --- Assets (the living, append-only surface) --------------------------------


class AssetOut(BaseModel):
    id: str
    kind: str
    canonical_key: str
    label: Optional[str] = None
    confidence: float
    is_live: bool
    first_seen: str  # humanized
    last_seen: str  # humanized
    sources: list[str] = []  # distinct observation sources (provenance)
    attributes: dict[str, Any] = Field(default_factory=dict)


class ObservationOut(BaseModel):
    source: str
    observed_at: str  # humanized
    confidence: float
    attributes: dict[str, Any] = Field(default_factory=dict)


# --- Findings (confirmed, evidence-backed, risk-ranked) ----------------------

FindingStatus = Literal["open", "triaged", "validated", "reported", "resolved"]


class FindingOut(BaseModel):
    id: str
    code: str
    severity: SeverityName
    title: str
    asset: str
    status: FindingStatus
    module: Optional[str] = None
    validated: bool = False
    risk_score: Optional[int] = None
    risk_band: Optional[ScoreClass] = None
    risk_rationale: Optional[str] = None
    occurrences: int = 1
    has_reproduction: bool = False
    found_at: str  # humanized
    evidence: dict[str, Any] = Field(default_factory=dict)


# --- Reports (client/program-ready deliverables) -----------------------------


class ReportSummaryOut(BaseModel):
    id: str
    code: str
    title: str
    format: str
    finding_count: int
    summary: Optional[str] = None
    severity_counts: dict[str, int] = Field(default_factory=dict)
    generated_at: str  # humanized


class ReportDetailOut(ReportSummaryOut):
    body: Optional[str] = None  # rendered Markdown
    document_uri: Optional[str] = None


# --- Audit log (the legal shield: every scope decision, append-only) ---------

AuditDecision = Literal["allow", "deny"]


class AuditEntryOut(BaseModel):
    id: str
    at: str  # humanized
    actor: str
    action: str
    target: Optional[str] = None
    decision: Optional[AuditDecision] = None
    reason: Optional[str] = None


# --- Scope submission (client-letter form / bounty policy -> ScopeRecord) ----

ScopeSourceKind = Literal["client_letter", "bounty_policy"]


class ScopeSubmissionIn(BaseModel):
    """An authorization form the operator transcribes from the signed letter, or a
    machine-readable bounty policy. The matching adapter normalizes it into the
    canonical ScopeRecord that the gate (`is_in_scope`) enforces. The engagement is
    taken from the URL, never from the body, so a scope can't be posted at another
    engagement."""

    source_kind: ScopeSourceKind
    form: dict[str, Any]
    roe_level: Optional[int] = Field(default=None, ge=0, le=4)
    roe_text: Optional[str] = None


# --- Engage (operator dispatches a gated active-plane job) --------------------

JobKind = Literal["recon", "validate", "exploit", "full"]
JobStatus = Literal[
    "queued", "claimed", "running", "paused_approval", "approved",
    "done", "failed", "canceled",
]


class EngageIn(BaseModel):
    """Operator request to run an engagement on the active plane. The job is created
    only if the engagement already has an active authorized scope; the active-plane
    agent re-gates every target before contact. `run_exploit` turns on the
    exploitation stage (still RoE-gated; destructive/DoS require an RoE opt-in)."""

    kind: JobKind = "recon"
    run_exploit: bool = False
    note: Optional[str] = None


class JobOut(BaseModel):
    id: str
    engagement_id: str
    kind: JobKind
    status: JobStatus
    run_exploit: bool = False
    roe_level: int = 0
    requested_by: str
    agent_id: Optional[str] = None
    paused_reason: Optional[str] = None
    stats: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
