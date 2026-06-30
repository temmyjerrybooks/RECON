"""Fixtures for risk tests — a FindingView factory with a fixed clock so scoring is
deterministic in assertions."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from risk import FindingView, Severity

ORG = "88888888-8888-8888-8888-888888888888"
ENG = "99999999-9999-9999-9999-999999999999"
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


def fv(
    code: str,
    *,
    severity: Severity = Severity.HIGH,
    title: str = "Some issue",
    asset: str = "api.acme.com",
    status: str = "validated",
    evidence: Optional[dict[str, Any]] = None,
    is_live: bool = True,
    age_days: Optional[float] = None,
) -> FindingView:
    first = NOW - timedelta(days=age_days) if age_days is not None else None
    return FindingView(
        code=code,
        severity=severity,
        title=title,
        asset=asset,
        status=status,
        evidence=evidence or {},
        is_live=is_live,
        first_seen=first,
    )
