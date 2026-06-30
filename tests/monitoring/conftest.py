"""Fixtures for monitoring/diff tests: an in-memory store + a programmable fake
collector whose output you change between runs to drive NEW/CHANGED/REMOVED."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, AsyncIterator

import pytest

from asset_graph import AssetKind, InMemoryAssetStore, Observation
from recon.passive.base import CollectionContext, Collector

ORG = "33333333-3333-3333-3333-333333333333"


@pytest.fixture
def store() -> InMemoryAssetStore:
    return InMemoryAssetStore()


@pytest.fixture
def context() -> CollectionContext:
    return CollectionContext(organization_id=ORG, domains=["acme.com"], engagement_id="e1")


class FakeCollector(Collector):
    """Yields whatever observations you put in `.batch`. Set `.boom=True` to
    simulate a source outage (collect raises) for anti-flap tests.

    Defaults to a PRESENCE-attesting source ('passivedns') so the liveness/REMOVED
    path is actually exercised — historical sources (CT) get no liveness vote
    (asset_graph.sources). Pass source/origin to model a different source."""

    def __init__(self, source: str = "passivedns", origin: str = "passivedns") -> None:
        self.source = source
        self.origin = origin
        self.batch: list[Observation] = []
        self.boom = False

    async def collect(self, context: CollectionContext) -> AsyncIterator[Observation]:
        for obs in self.batch:
            yield obs
        if self.boom:
            raise RuntimeError("simulated source outage")


@pytest.fixture
def collector() -> FakeCollector:
    return FakeCollector()


def obs(
    key: str,
    *,
    kind: AssetKind = AssetKind.SUBDOMAIN,
    attributes: dict[str, Any] | None = None,
    when: datetime | None = None,
    source: str = "passivedns",
) -> Observation:
    return Observation(
        organization_id=ORG,
        kind=kind,
        key=key,
        source=source,
        confidence=0.6,
        observed_at=when or datetime.now(timezone.utc),
        attributes=attributes or {},
        engagement_id="e1",
    )
