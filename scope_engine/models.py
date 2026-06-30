"""Canonical scope model.

Every authorization source (client letter, bounty policy, VDP) is normalized by
its adapter into these objects. The enforcement layer reads ONLY these — so all
sources are gated identically. This mirrors the SQL tables scope_records and
scope_targets in db/001_core_schema.sql.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class Disposition(str, Enum):
    INCLUDE = "include"
    EXCLUDE = "exclude"


class MatchKind(str, Enum):
    EXACT = "exact"                 # whole-string, case-insensitive
    DOMAIN_SUFFIX = "domain_suffix" # host itself or any subdomain of it
    IP_ADDRESS = "ip_address"       # single IP (v4/v6), normalized
    CIDR = "cidr"                   # target IP contained in network
    URL_GLOB = "url_glob"           # fnmatch-style glob over a URL/path
    REGEX = "regex"                 # anchored search; fails closed on error


class AuthSourceKind(str, Enum):
    CLIENT_LETTER = "client_letter"
    BOUNTY_POLICY = "bounty_policy"
    VDP_POLICY = "vdp_policy"
    MANUAL_GRANT = "manual_grant"


@dataclass(frozen=True)
class ScopeTarget:
    """One approved or excluded target within a scope."""
    disposition: Disposition
    match_type: MatchKind
    pattern: str
    note: str = ""

    def __post_init__(self):
        if not self.pattern or not self.pattern.strip():
            raise ValueError("ScopeTarget.pattern must be non-empty")


@dataclass
class TimeWindow:
    """Inclusive-start, exclusive-end window in UTC."""
    start: datetime
    end: Optional[datetime] = None  # None = open-ended

    def contains(self, when: datetime) -> bool:
        when = _as_utc(when)
        if when < _as_utc(self.start):
            return False
        if self.end is not None and when >= _as_utc(self.end):
            return False
        return True


@dataclass
class ScopeRecord:
    """The canonical, source-agnostic scope the enforcement layer trusts."""
    engagement_id: str
    source_kind: AuthSourceKind
    targets: list[ScopeTarget] = field(default_factory=list)
    allowed_test_types: frozenset[str] = frozenset()
    max_requests_per_minute: Optional[int] = None
    testing_window: Optional[TimeWindow] = None
    is_active: bool = True
    provenance: dict = field(default_factory=dict)  # raw doc uri, sha256, adapter

    @property
    def includes(self) -> list[ScopeTarget]:
        return [t for t in self.targets if t.disposition is Disposition.INCLUDE]

    @property
    def excludes(self) -> list[ScopeTarget]:
        return [t for t in self.targets if t.disposition is Disposition.EXCLUDE]

    def permits_test_type(self, test_type: str) -> bool:
        return test_type in self.allowed_test_types


@dataclass(frozen=True)
class Decision:
    """Result of a scope check. Always carries a human-readable reason for audit."""
    allowed: bool
    reason: str
    matched: Optional[ScopeTarget] = None

    def __bool__(self) -> bool:
        return self.allowed


def _as_utc(dt: datetime) -> datetime:
    """Treat naive datetimes as UTC; convert aware ones to UTC. Keeps comparisons safe."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
