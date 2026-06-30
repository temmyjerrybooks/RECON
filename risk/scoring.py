"""Risk scoring — severity × exposure × asset-importance, reproducible + explained.

Severity sets the base; exposure (is it live? recently exposed?) and asset
importance (sensitive-keyword host, an authentication surface) modulate it. The
function is PURE given the finding view and an injected `now`, evaluates factors in
a FIXED order, and builds the rationale deterministically — so re-scoring unchanged
inputs yields the same score AND the same reason string. Tested directly.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from intel import SENSITIVE_KEYWORDS

from .models import FindingView, RiskScore, Severity, band_of

# Severity base — the dominant term.
_SEVERITY_BASE = {
    Severity.CRITICAL: 90,
    Severity.HIGH: 68,
    Severity.MEDIUM: 45,
    Severity.LOW: 22,
    Severity.INFO: 8,
}

_NOT_LIVE = -28      # a vuln on a dead asset is materially lower risk
_FRESH = 6           # recently-exposed surface is hotter
_AUTH_SURFACE = 8    # an exposed login/admin endpoint
_FRESH_WINDOW = timedelta(days=30)

_AUTH_MARKERS = ("/admin", "/login", "/sign_in", "/signin", "/wp-admin", "/dashboard", "/manager")
_SEPS = ".-_/:@"


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _host_and_path(asset: str) -> tuple[str, str]:
    a = (asset or "").strip().lower()
    if "://" in a:
        a = a.split("://", 1)[1]
    host_authority = a.split("/", 1)[0]
    path = "/" + a.split("/", 1)[1] if "/" in a else ""
    # strip a port off the authority
    host = host_authority.split(":", 1)[0] if host_authority.count(":") == 1 else host_authority
    return host, path


def _sensitive_keyword(host: str) -> Optional[tuple[str, int]]:
    tokens = {host}
    cur = ""
    for ch in host:
        if ch in _SEPS:
            if cur:
                tokens.add(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        tokens.add(cur)
    # deterministic: strongest keyword wins, tie-broken by name
    best: Optional[tuple[str, int]] = None
    for kw in sorted(SENSITIVE_KEYWORDS, key=lambda k: (-SENSITIVE_KEYWORDS[k], k)):
        if kw in tokens:
            best = (kw, SENSITIVE_KEYWORDS[kw])
            break
    return best


def score_finding(fv: FindingView, *, now: Optional[datetime] = None) -> RiskScore:
    now = now or datetime.now(timezone.utc)
    host, path = _host_and_path(fv.asset)
    factors: list[dict] = []

    # 1. severity base (always present, dominant)
    base = _SEVERITY_BASE.get(fv.severity, 8)
    factors.append({"id": "severity", "points": base, "detail": fv.severity.value})

    # 2. exposure
    if not fv.is_live:
        factors.append({"id": "not_live", "points": _NOT_LIVE, "detail": "asset is not currently live"})
    elif fv.first_seen is not None and (_as_utc(now) - _as_utc(fv.first_seen)) <= _FRESH_WINDOW:
        factors.append({"id": "fresh", "points": _FRESH, "detail": "recently-exposed surface"})

    # 3. asset importance
    kw = _sensitive_keyword(host)
    if kw is not None:
        pts = min(10, round(kw[1] / 3))
        factors.append({"id": "sensitive_asset", "points": pts, "detail": f"sensitive-keyword asset ('{kw[0]}')"})
    if any(m in path for m in _AUTH_MARKERS):
        factors.append({"id": "auth_surface", "points": _AUTH_SURFACE, "detail": "exposes an authentication surface"})

    score = max(0, min(100, sum(f["points"] for f in factors)))
    parts = [f"severity {fv.severity.value}"]
    for f in factors:
        if f["id"] != "severity":
            sign = "+" if f["points"] >= 0 else ""
            parts.append(f"{f['detail']} ({sign}{f['points']})")
    rationale = "; ".join(parts) + "."
    rationale = rationale[0].upper() + rationale[1:]
    return RiskScore(score=score, band=band_of(score), rationale=rationale, factors=factors)
