"""Fixtures for intel tests — AssetView/ChangeView factories with a fixed clock so
scoring is deterministic and reproducible in assertions."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from asset_graph import AssetKind
from intel.models import AssetView, ChangeView

ORG = "44444444-4444-4444-4444-444444444444"
NOW = datetime(2026, 6, 19, 12, 0, 0, tzinfo=timezone.utc)

_UNSET = object()  # so callers can pass asset_id=None explicitly (NULL in Postgres)


def av(
    canonical_key: str,
    *,
    asset_id: Any = _UNSET,
    kind: AssetKind = AssetKind.SUBDOMAIN,
    attributes: Optional[dict[str, Any]] = None,
    age_days: float = 100.0,
    is_live: bool = True,
) -> AssetView:
    first = NOW - timedelta(days=age_days)
    return AssetView(
        asset_id=canonical_key if asset_id is _UNSET else asset_id,
        kind=kind,
        canonical_key=canonical_key,
        attributes=attributes or {},
        first_seen=first,
        last_seen=NOW,
        is_live=is_live,
    )


def cv(
    asset: str,
    *,
    change_type: str = "changed",
    detail: Optional[dict[str, Any]] = None,
    source: str = "passivedns",
    asset_id: Optional[str] = None,
) -> ChangeView:
    return ChangeView(
        change_type=change_type,
        asset=asset,
        source=source,
        detail=detail or {},
        at=NOW,
        asset_id=asset_id or asset,
    )
