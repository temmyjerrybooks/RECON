"""Signal scoring — score assets and changes by interestingness.

Two hard requirements drive the design:

  1. REPRODUCIBLE + EXPLAINABLE. Re-running the scorer over UNCHANGED inputs must
     produce the SAME score AND the SAME human-readable reason string. Otherwise
     the triage queue churns and operators stop trusting it. We get this by making
     every scorer a PURE function of its inputs plus an injected `now`, evaluating
     factors in a FIXED order, and breaking every tie deterministically (never by
     dict/set iteration order). The determinism test asserts this directly.

  2. REAPPEARED is its OWN high-signal class, never folded into NEW. Infrastructure
     that was taken down and brought back is interesting in a way a brand-new asset
     is not, so it is scored by `score_change`, not `score_asset`.

Nothing here asserts a vulnerability — these are interestingness hypotheses for the
operator (THE WALL; see intel.models).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from asset_graph import AssetKind

from .models import AssetView, ChangeView, Factor, ScoredSignal, classify

# --- weights (single source of truth; documented so scores are explainable) -----

# Freshness: newly-appeared surface is where you look first. Tiered by age.
_FRESH_1D = 30
_FRESH_7D = 18
_FRESH_30D = 8

# Sensitive hostname keywords -> weight. A host whose name screams "VPN" / "admin"
# / "staging" is higher-value to assess. We add ONE keyword's weight (the strongest
# match), not the sum, so a name like "admin-vpn" doesn't double-count.
SENSITIVE_KEYWORDS: dict[str, int] = {
    "admin": 28,
    "vpn": 26,
    "vault": 24,
    "citrix": 24,
    "rdp": 24,
    "jenkins": 24,
    "sso": 22,
    "gitlab": 22,
    "internal": 22,
    "staging": 20,
    "git": 18,
    "remote": 18,
    "grafana": 18,
    "kibana": 18,
    "jira": 16,
    "confluence": 16,
    "uat": 16,
    "api": 16,
    "portal": 16,
    "dev": 14,
    "stage": 14,
    "ftp": 14,
    "test": 12,
    "mail": 10,
}

_EXPOSED_LOGIN = 26  # an admin/login interface is directly assessable
_NEW_TECH = 16  # identified technology stack (fingerprint to map to known issues)
_CERT_ANOMALY = 12  # self-signed / odd issuer
_REAPPEARED = 55  # taken-down-and-back infra: its own HIGH-signal class (never folded into NEW)

_LOGIN_MARKERS = ("/admin", "/login", "/wp-admin", "/manager", "/dashboard", "/signin", "/sign-in")


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _freshness(first_seen: datetime, now: datetime) -> Optional[Factor]:
    age = _as_utc(now) - _as_utc(first_seen)
    if age <= timedelta(days=1):
        return Factor("fresh_surface", _FRESH_1D, "surfaced in the last 24h", {"age_days": 0})
    if age <= timedelta(days=7):
        return Factor("fresh_surface", _FRESH_7D, "surfaced in the last 7 days", {"age_days": age.days})
    if age <= timedelta(days=30):
        return Factor("fresh_surface", _FRESH_30D, "surfaced in the last 30 days", {"age_days": age.days})
    return None


def _sensitive_keyword(canonical_key: str) -> Optional[Factor]:
    label = canonical_key.lower()
    # Deterministic: consider keywords by (descending weight, then name) and take
    # the first that token-matches, so the choice never depends on dict order.
    for kw in sorted(SENSITIVE_KEYWORDS, key=lambda k: (-SENSITIVE_KEYWORDS[k], k)):
        if _token_match(label, kw):
            return Factor(
                "sensitive_hostname",
                SENSITIVE_KEYWORDS[kw],
                f"name contains the sensitive keyword '{kw}'",
                {"keyword": kw},
            )
    return None


def _token_match(label: str, kw: str) -> bool:
    """Match a keyword as a label token (between dots/dashes/slashes/colons), so
    'vpn.acme.com' matches 'vpn' but 'developers.acme.com' does not match 'dev'."""
    seps = ".-_/:@"
    tokens = {label}
    cur = ""
    parts = []
    for ch in label:
        if ch in seps:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    tokens.update(p for p in parts if p)
    return kw in tokens


def _exposed_login(av: AssetView) -> Optional[Factor]:
    key = av.canonical_key.lower()
    title = str(av.attributes.get("title", "")).lower()
    path = str(av.attributes.get("path", "")).lower()
    hay = f"{key} {path}"
    if any(m in hay for m in _LOGIN_MARKERS) or "login" in title or "sign in" in title:
        return Factor("exposed_login", _EXPOSED_LOGIN, "exposes an admin/login interface", {})
    return None


def _technology(av: AssetView) -> Optional[Factor]:
    product = av.attributes.get("product") or av.attributes.get("tech")
    if av.kind is AssetKind.TECHNOLOGY:
        product = product or av.canonical_key
    if not product:
        return None
    version = av.attributes.get("version")
    tech = f"{product} {version}".strip() if version else str(product)
    return Factor("new_tech", _NEW_TECH, f"runs identified technology ({tech})", {"tech": tech})


def _cert_anomaly(av: AssetView) -> Optional[Factor]:
    if av.kind is not AssetKind.CERTIFICATE:
        return None
    if av.attributes.get("self_signed"):
        return Factor("cert_anomaly", _CERT_ANOMALY, "self-signed certificate", {})
    issuer = str(av.attributes.get("issuer", "")).lower()
    if issuer and "let's encrypt" not in issuer and "digicert" not in issuer and "sectigo" not in issuer:
        return Factor("cert_anomaly", _CERT_ANOMALY // 2, f"certificate from an uncommon issuer ({issuer})", {})
    return None


_HEADLINES = {
    "fresh_surface": "Freshly-appeared surface, not yet assessed",
    "sensitive_hostname": "Sensitive-keyword host exposed",
    "exposed_login": "Exposed admin/login interface",
    "new_tech": "Identified technology stack",
    "cert_anomaly": "Certificate anomaly",
}


def _compose(
    *,
    asset: str,
    asset_id: Optional[str],
    factors: list[Factor],
    dedupe_key: str,
) -> Optional[ScoredSignal]:
    """Assemble a ScoredSignal from factors deterministically. None if no signal."""
    present = [f for f in factors if f is not None and f.points > 0]
    if not present:
        return None
    score = min(100, sum(f.points for f in present))
    # Dominant factor = most points; tie-break by the FIXED factor order (index),
    # never by iteration order, so the headline is reproducible.
    dominant = max(range(len(present)), key=lambda i: (present[i].points, -i))
    dom = present[dominant]
    headline = _HEADLINES.get(dom.id, "Triage signal")
    # A fresh + sensitive host gets a sharper headline than either alone.
    kw = next((f.detail.get("keyword") for f in present if f.id == "sensitive_hostname"), None)
    if kw and any(f.id == "fresh_surface" for f in present):
        headline = f"Fresh '{kw}' host, never assessed"
    elif kw and dom.id == "sensitive_hostname":
        headline = f"Sensitive '{kw}' host exposed"
    rationale = "; ".join(f.fragment for f in present)
    rationale = rationale[0].upper() + rationale[1:] + "." if rationale else rationale
    return ScoredSignal(
        dedupe_key=dedupe_key,
        score=score,
        severity_class=classify(score),
        headline=headline,
        rationale=rationale,
        asset=asset,
        kind=dom.id,
        evidence={"factors": [{"id": f.id, "points": f.points, **f.detail} for f in present]},
        asset_id=asset_id,
    )


def score_asset(av: AssetView, *, now: Optional[datetime] = None) -> Optional[ScoredSignal]:
    """Score a LIVE asset's interestingness. Returns None for non-live assets
    (their disappearance is a change-feed concern, not a triage hypothesis) and for
    assets with no interesting factor. Pure + deterministic given `now`."""
    if not av.is_live:
        return None
    now = now or datetime.now(timezone.utc)
    # FIXED factor order — this ordering is part of the determinism contract.
    factors = [
        _freshness(av.first_seen, now),
        _sensitive_keyword(av.canonical_key),
        _exposed_login(av),
        _technology(av),
        _cert_anomaly(av),
    ]
    return _compose(
        asset=av.canonical_key,
        asset_id=av.asset_id,
        factors=[f for f in factors if f is not None],
        dedupe_key=f"asset:{av.asset_id or av.canonical_key}",
    )


def score_change(cv: ChangeView, *, now: Optional[datetime] = None) -> Optional[ScoredSignal]:
    """Score a change event. REAPPEARED is its own high-signal class (never folded
    into NEW). Other change types are left to `score_asset` over current state."""
    if cv.change_type != "changed" or not cv.detail.get("reappeared"):
        return None
    score = min(100, _REAPPEARED)
    return ScoredSignal(
        dedupe_key=f"reappeared:{cv.asset_id or cv.asset}",
        score=score,
        severity_class=classify(score),
        headline="Infrastructure reappeared",
        rationale=(
            "Asset was previously taken down (marked not-live) and has been observed "
            "again — re-stood-up infrastructure warrants a fresh look."
        ),
        asset=cv.asset,
        kind="reappeared",
        evidence={"change_source": cv.source, "reappeared": True},
        asset_id=cv.asset_id,
    )
