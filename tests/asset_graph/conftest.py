"""Shared fixtures for asset-graph tests."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

import pytest

from asset_graph import AssetGraphWriter, AssetKind, InMemoryAssetStore, Observation

ORG = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def store() -> InMemoryAssetStore:
    return InMemoryAssetStore()


@pytest.fixture
def writer(store: InMemoryAssetStore) -> AssetGraphWriter:
    return AssetGraphWriter(store)


@pytest.fixture
def make_obs() -> Callable[..., Observation]:
    """Factory for Observations with sane defaults; override any field via kwargs."""

    def _make(
        key: str = "api.acme.com",
        *,
        kind: AssetKind = AssetKind.SUBDOMAIN,
        source: str = "crtsh",
        confidence: float = 0.5,
        organization_id: str = ORG,
        observed_at: datetime | None = None,
        attributes: dict[str, Any] | None = None,
        **kw: Any,
    ) -> Observation:
        return Observation(
            organization_id=organization_id,
            kind=kind,
            key=key,
            source=source,
            confidence=confidence,
            observed_at=observed_at or datetime(2026, 6, 1, tzinfo=timezone.utc),
            attributes=attributes or {},
            **kw,
        )

    return _make
