"""Bug bounty program policy adapter.

Bounty programs publish machine-readable scope. This adapter accepts a normalized
list of structured scope entries (the shape HackerOne/Bugcrowd expose), e.g.:

    {
      "engagement_id": "h1-acme",
      "scope": [
        {"asset_identifier": "*.acme.com",      "asset_type": "WILDCARD",   "eligible": true},
        {"asset_identifier": "api.acme.com",    "asset_type": "URL",        "eligible": true},
        {"asset_identifier": "198.51.100.0/24", "asset_type": "CIDR",       "eligible": true},
        {"asset_identifier": "blog.acme.com",   "asset_type": "URL",        "eligible": false}
      ],
      "permitted_tests": ["recon_active", "web_owasp"],
      "max_requests_per_minute": 60
    }

`eligible: false` entries become exclusions. Asset types are mapped to our
MatchKind vocabulary; unknown types fall back to a safe domain/URL classification.
"""
from __future__ import annotations

from ..models import (
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
)
from .base import ScopeAdapter
from .client_letter import classify

# Map common program asset-type vocabularies onto our MatchKind.
_ASSET_TYPE_MAP = {
    "WILDCARD": MatchKind.DOMAIN_SUFFIX,
    "DOMAIN": MatchKind.DOMAIN_SUFFIX,
    "URL": MatchKind.URL_GLOB,
    "CIDR": MatchKind.CIDR,
    "IP_ADDRESS": MatchKind.IP_ADDRESS,
    "IP": MatchKind.IP_ADDRESS,
}


class BountyPolicyAdapter(ScopeAdapter):
    source_kind = AuthSourceKind.BOUNTY_POLICY

    def _match_kind(self, asset_type: str, identifier: str) -> MatchKind:
        mk = _ASSET_TYPE_MAP.get((asset_type or "").upper())
        # If the program tags it URL but the identifier is a bare wildcard domain,
        # trust the shape over the label.
        if mk is MatchKind.URL_GLOB and identifier.strip().startswith("*."):
            return MatchKind.DOMAIN_SUFFIX
        return mk or classify(identifier)

    def parse(self, raw: dict) -> ScopeRecord:
        if "engagement_id" not in raw:
            raise ValueError("bounty policy missing engagement_id")
        entries = raw.get("scope", [])
        if not any(e.get("eligible", True) for e in entries):
            raise ValueError("bounty policy has no in-scope (eligible) assets")

        targets: list[ScopeTarget] = []
        for e in entries:
            ident = e["asset_identifier"]
            kind = self._match_kind(e.get("asset_type", ""), ident)
            disp = Disposition.INCLUDE if e.get("eligible", True) else Disposition.EXCLUDE
            note = "bounty in-scope" if disp is Disposition.INCLUDE else "bounty out-of-scope"
            targets.append(ScopeTarget(disp, kind, ident, note))

        return ScopeRecord(
            engagement_id=str(raw["engagement_id"]),
            source_kind=self.source_kind,
            targets=targets,
            allowed_test_types=frozenset(raw.get("permitted_tests", [])),
            max_requests_per_minute=raw.get("max_requests_per_minute"),
            is_active=bool(raw.get("is_active", True)),
            provenance=dict(raw.get("provenance", {})),
        )
