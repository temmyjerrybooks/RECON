"""Fixtures for gated active-recon tests: a scope factory, an in-memory store +
audit sink, and a recording rate limiter (counts acquisitions without sleeping)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from asset_graph import InMemoryAssetStore
from audit import InMemoryAuditSink
from scope_engine import (
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
)

ORG = "55555555-5555-5555-5555-555555555555"
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


def make_scope(includes, excludes=(), *, active=True, window=None, test_types=("recon_active",)):
    targets = [ScopeTarget(Disposition.INCLUDE, k, p) for k, p in includes]
    targets += [ScopeTarget(Disposition.EXCLUDE, k, p) for k, p in excludes]
    return ScopeRecord(
        engagement_id="e1",
        source_kind=AuthSourceKind.CLIENT_LETTER,
        targets=targets,
        allowed_test_types=frozenset(test_types),
        testing_window=window,
        is_active=active,
    )


class RecordingLimiter:
    """Counts acquisitions; never sleeps (keeps runner tests fast)."""

    def __init__(self) -> None:
        self.acquired = 0

    async def acquire(self, n: int = 1) -> None:
        self.acquired += n


@pytest.fixture
def store() -> InMemoryAssetStore:
    return InMemoryAssetStore()


@pytest.fixture
def audit() -> InMemoryAuditSink:
    return InMemoryAuditSink()


@pytest.fixture
def limiter() -> RecordingLimiter:
    return RecordingLimiter()
