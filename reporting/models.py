"""Reporting types.

A report is the client/program-ready DELIVERABLE built from validated, risk-scored
findings. Two doctrine points are baked into the model:

  * `ReportFinding.reproduction` is OPERATOR-AUTHORED prose. The platform never
    auto-generates exploit steps; the renderer shows what the operator wrote (or a
    placeholder), alongside the captured (already-redacted) evidence as proof.
  * remediation guidance is original and short (see reporting.remediation) — we
    never paste large copyrighted external blocks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from risk import Severity  # the one severity enum across the stack


class ReportFormat(str, Enum):
    MARKDOWN = "Markdown"
    PDF = "PDF"


@dataclass(frozen=True)
class ReportContext:
    """Engagement framing for the report header + authorization/methodology section."""

    title: str
    client: str
    engagement_name: str
    engagement_id: str
    window: str
    authorization_source: str  # e.g. "client authorization letter"
    roe_level: int
    scope_summary: str
    generated_at: datetime


@dataclass(frozen=True)
class ReportFinding:
    """One finding as it appears in a report (projection of a risk-scored finding)."""

    code: str
    title: str
    severity: Severity
    risk_score: int
    risk_band: str
    asset: str
    status: str
    module: str
    evidence: dict[str, Any] = field(default_factory=dict)
    risk_rationale: str = ""
    occurrences: int = 1
    reproduction: Optional[str] = None  # operator-authored; NEVER auto-generated


@dataclass(frozen=True)
class Report:
    code: str
    title: str
    format: ReportFormat
    finding_count: int
    severity_counts: dict[str, int]
    summary: str
    body: str  # the rendered Markdown
    dedupe_key: str
    document_uri: Optional[str] = None
