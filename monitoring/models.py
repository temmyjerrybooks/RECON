"""Monitoring types + the semantic-aware material-attribute rules.

`material_diff` is the heart of CHANGED detection: it compares ONLY the attribute
keys that materially describe an asset (per kind), ignoring volatile noise
(timestamps, record ids, randomized tokens). That keeps dynamic/randomized
responses from masquerading as real changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Mapping, Optional

from asset_graph import AssetKind


class RunStatus(str, Enum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class ChangeType(str, Enum):
    NEW = "new"
    CHANGED = "changed"
    REMOVED = "removed"


# Per-kind allowlist of attributes whose change is MATERIAL. Anything not listed
# (crtsh_id, not_before/after, queried_domain, fetch timestamps, …) is volatile
# and never raises a CHANGED event. Discovery-only sources (CT) populate none of
# these, so they correctly produce NEW, not CHANGED.
MATERIAL_ATTRS: dict[AssetKind, frozenset[str]] = {
    AssetKind.DOMAIN: frozenset({"resolved_ip", "cname"}),
    AssetKind.SUBDOMAIN: frozenset({"resolved_ip", "cname"}),
    AssetKind.HOST: frozenset({"resolved_ip", "cname"}),
    AssetKind.IP: frozenset({"asn", "org", "ptr"}),
    AssetKind.SERVICE: frozenset({"banner", "product", "version", "tls"}),
    AssetKind.ENDPOINT: frozenset({"status", "title", "tech"}),
    AssetKind.CERTIFICATE: frozenset({"fingerprint", "sans", "issuer"}),
    AssetKind.TECHNOLOGY: frozenset({"version"}),
}


def material_diff(
    kind: AssetKind, old_attrs: Mapping[str, Any], new_attrs: Mapping[str, Any]
) -> dict[str, tuple[Any, Any]]:
    """Return {key: (old, new)} for MATERIAL attributes that changed. Empty = no
    material change (semantic-aware: volatile keys are ignored)."""
    keys = MATERIAL_ATTRS.get(kind, frozenset())
    changed: dict[str, tuple[Any, Any]] = {}
    for key in keys:
        if key not in new_attrs:
            continue  # the new observation didn't assert this attribute
        old = old_attrs.get(key)
        if old is None:
            continue  # first appearance of a material attr is enrichment, not a change
        new = new_attrs.get(key)
        if old != new:
            changed[key] = (old, new)
    return changed


# Default interestingness per change type (Phase 4 intel refines this).
_BASE_SIGNAL = {ChangeType.NEW: 55, ChangeType.CHANGED: 40, ChangeType.REMOVED: 30}


def default_signal(change_type: ChangeType) -> int:
    return _BASE_SIGNAL.get(change_type, 30)


@dataclass
class CollectionRun:
    id: str
    organization_id: str
    source: str
    scope: list[str]
    status: RunStatus
    engagement_id: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    observed_count: int = 0


@dataclass
class ChangeEvent:
    organization_id: str
    change_type: ChangeType
    title: str
    asset: str
    source: str
    signal: int
    asset_id: Optional[str] = None
    engagement_id: Optional[str] = None
    run_id: Optional[str] = None
    detail: dict[str, Any] = field(default_factory=dict)
