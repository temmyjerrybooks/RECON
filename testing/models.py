"""Testing types: what a module is handed, what it produces, and the validated
Finding it becomes.

THE WALL (the other side of it): intel/ emits HYPOTHESES; testing/ emits FINDINGS,
and a finding only exists once a module has CONFIRMED exploitability (a matcher
fired / a payload was reflected). A `CandidateFinding` with `confirmed=False` is a
lead, not a finding, and the orchestrator never writes it as one.

Evidence is crown-jewels: `redact_evidence` scrubs obvious secrets (auth headers,
cookies, tokens) before anything is stored, and caps size — we never persist raw
credentials (§1.C).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class Severity(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    INFO = "Info"


_SEVERITY_ALIASES = {
    "critical": Severity.CRITICAL,
    "high": Severity.HIGH,
    "medium": Severity.MEDIUM,
    "moderate": Severity.MEDIUM,
    "low": Severity.LOW,
    "info": Severity.INFO,
    "informational": Severity.INFO,
    "unknown": Severity.INFO,
}


def normalize_severity(value: str) -> Severity:
    return _SEVERITY_ALIASES.get((value or "").strip().lower(), Severity.INFO)


@dataclass(frozen=True)
class TestTarget:
    """One concrete thing the orchestrator may test. `target` is the host/URL the
    gate authorizes and the tool hits; the rest is asset context for module
    selection and finding attribution."""

    __test__ = False  # not a pytest test class

    target: str
    asset_id: Optional[str] = None
    kind: Optional[str] = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CandidateFinding:
    """A module's raw output for one target. `confirmed` distinguishes a validated
    exploit (becomes a Finding) from a mere detection/lead (does not)."""

    title: str
    severity: Severity
    asset: str
    confirmed: bool
    evidence: dict[str, Any] = field(default_factory=dict)
    signature: str = ""  # stable per-issue id (e.g. template id) for dedupe


@dataclass(frozen=True)
class Finding:
    """A validated, evidence-backed issue ready for risk scoring (Phase 7) and
    reporting (Phase 8)."""

    code: str
    severity: Severity
    title: str
    asset: str
    module: str
    evidence: dict[str, Any]
    dedupe_key: str
    validated: bool = True


# --- evidence redaction ---------------------------------------------------------

_SECRET_KEYS = re.compile(
    r"(authorization|cookie|set-cookie|x-api-key|api[_-]?key|token|secret|password|passwd|"
    r"session|bearer)", re.IGNORECASE
)
_SECRET_LINE = re.compile(
    r"(?im)^(authorization|cookie|set-cookie|x-api-key|proxy-authorization)\s*:\s*.*$"
)
_MAX_FIELD = 4000


def redact_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """Scrub obvious secrets and cap size before storing evidence. Never persist
    raw credentials/tokens (§1.C). Best-effort + conservative: redact-on-doubt."""
    out: dict[str, Any] = {}
    for key, value in evidence.items():
        if _SECRET_KEYS.search(key):
            out[key] = "[REDACTED]"
            continue
        if isinstance(value, str):
            scrubbed = _SECRET_LINE.sub(lambda m: m.group(0).split(":", 1)[0] + ": [REDACTED]", value)
            out[key] = scrubbed[:_MAX_FIELD]
        elif isinstance(value, dict):
            out[key] = redact_evidence(value)
        else:
            out[key] = value
    return out
