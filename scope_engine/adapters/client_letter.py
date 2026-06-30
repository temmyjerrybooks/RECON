"""Client pentest authorization adapter.

Input is a structured authorization form the operator fills in after reading the
signed letter — not free prose. Example:

    {
      "engagement_id": "eng-2026-014",
      "in_scope":  ["*.acme.com", "203.0.113.0/24"],
      "out_of_scope": ["payments.acme.com", "*.staging.acme.com"],
      "allowed_test_types": ["recon_active", "web_owasp"],
      "max_requests_per_minute": 120,
      "window": {"start": "2026-07-01T00:00:00Z", "end": "2026-07-14T23:59:59Z"},
      "provenance": {"raw_document_uri": "s3://letters/acme.pdf", "sha256": "..."}
    }

Each scope string is classified into a MatchKind by shape (CIDR / IP / wildcard
domain / bare domain / URL).
"""
from __future__ import annotations

import ipaddress
from datetime import datetime

from ..models import (
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
    TimeWindow,
)
from .base import ScopeAdapter


def classify(token: str) -> MatchKind:
    """Infer a match kind from the shape of a scope string."""
    s = token.strip()
    if "/" in s and not s.startswith(("http://", "https://")):
        try:
            ipaddress.ip_network(s, strict=False)
            return MatchKind.CIDR
        except ValueError:
            pass
    try:
        ipaddress.ip_address(s)
        return MatchKind.IP_ADDRESS
    except ValueError:
        pass
    if s.startswith("*.") or (s.count("*") and "." in s and "://" not in s):
        return MatchKind.DOMAIN_SUFFIX
    if "://" in s or "/" in s:
        return MatchKind.URL_GLOB
    return MatchKind.DOMAIN_SUFFIX


def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class ClientLetterAdapter(ScopeAdapter):
    source_kind = AuthSourceKind.CLIENT_LETTER

    def parse(self, raw: dict) -> ScopeRecord:
        if "engagement_id" not in raw:
            raise ValueError("authorization form missing engagement_id")
        if not raw.get("in_scope"):
            raise ValueError("authorization form must list at least one in_scope target")

        targets: list[ScopeTarget] = []
        for tok in raw.get("in_scope", []):
            targets.append(ScopeTarget(Disposition.INCLUDE, classify(tok), tok, "client letter in-scope"))
        for tok in raw.get("out_of_scope", []):
            targets.append(ScopeTarget(Disposition.EXCLUDE, classify(tok), tok, "client letter exclusion"))

        window = None
        if raw.get("window"):
            w = raw["window"]
            window = TimeWindow(_parse_dt(w["start"]), _parse_dt(w["end"]) if w.get("end") else None)

        return ScopeRecord(
            engagement_id=str(raw["engagement_id"]),
            source_kind=self.source_kind,
            targets=targets,
            allowed_test_types=frozenset(raw.get("allowed_test_types", [])),
            max_requests_per_minute=raw.get("max_requests_per_minute"),
            testing_window=window,
            is_active=bool(raw.get("is_active", True)),
            provenance=dict(raw.get("provenance", {})),
        )
