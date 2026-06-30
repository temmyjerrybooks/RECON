"""Fixtures for reporting tests — report context + finding factories with a fixed
clock so rendered output is deterministic."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from reporting import ReportContext, ReportFinding
from risk import Severity

ORG = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
ENG = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


def context(**over: Any) -> ReportContext:
    base = dict(
        title="Acme Corp — External Assessment",
        client="Acme Corp",
        engagement_name="Q3 External",
        engagement_id=ENG,
        window="20 Jun → 03 Jul 2026",
        authorization_source="client authorization letter",
        roe_level=3,
        scope_summary="*.acme.com, 203.0.113.0/24 (payments.acme.com excluded)",
        generated_at=NOW,
    )
    base.update(over)
    return ReportContext(**base)


def rf(
    code: str,
    *,
    title: str = "SQL injection — authentication bypass",
    severity: Severity = Severity.CRITICAL,
    risk_score: int = 98,
    risk_band: str = "crit",
    asset: str = "203.0.113.42",
    status: str = "validated",
    module: str = "nuclei",
    evidence: Optional[dict] = None,
    risk_rationale: str = "Severity Critical; exposes an authentication surface (+8).",
    occurrences: int = 1,
    reproduction: Optional[str] = None,
) -> ReportFinding:
    return ReportFinding(
        code=code,
        title=title,
        severity=severity,
        risk_score=risk_score,
        risk_band=risk_band,
        asset=asset,
        status=status,
        module=module,
        evidence=evidence or {"template_id": "CVE-2024-0402", "matched_at": "https://203.0.113.42/x"},
        risk_rationale=risk_rationale,
        occurrences=occurrences,
        reproduction=reproduction,
    )
