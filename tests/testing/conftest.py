"""Fixtures for Phase-6 testing: scope/RoE factories, in-memory stores, a recording
rate limiter, and a fixture exploit module whose findings you control."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

import pytest

from audit import InMemoryAuditSink
from recon.active.executor import CommandResult
from scope_engine import (
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
)
from testing import (
    CandidateFinding,
    ExploitModule,
    InMemoryFindingStore,
    ModuleSpec,
    RulesOfEngagement,
    TestTarget,
    ToolInvocation,
)
from testing.roe import TestIntensity

ORG = "66666666-6666-6666-6666-666666666666"
ENG = "77777777-7777-7777-7777-777777777777"
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


def make_scope(includes=((MatchKind.DOMAIN_SUFFIX, "*.acme.com"),), excludes=(), *, active=True, window=None):
    targets = [ScopeTarget(Disposition.INCLUDE, k, p) for k, p in includes]
    targets += [ScopeTarget(Disposition.EXCLUDE, k, p) for k, p in excludes]
    return ScopeRecord(
        engagement_id=ENG,
        source_kind=AuthSourceKind.CLIENT_LETTER,
        targets=targets,
        allowed_test_types=frozenset({"recon_active", "web_owasp"}),
        testing_window=window,
        is_active=active,
    )


def make_roe(level: int = 3, *, test_types=("recon_active", "web_owasp")):
    return RulesOfEngagement.from_level(level, frozenset(test_types))


class FixtureModule(ExploitModule):
    """An exploit module whose candidates you dictate — no real tool involved."""

    def __init__(self, spec: ModuleSpec, candidates: Optional[list[CandidateFinding]] = None) -> None:
        self.spec = spec
        self._candidates = candidates or []

    def build_invocation(self, targets: list[TestTarget]) -> ToolInvocation:
        return ToolInvocation(argv=["fixturetool", self.spec.name], stdin="\n".join(t.target for t in targets))

    def parse(self, result: CommandResult, targets: list[TestTarget]) -> list[CandidateFinding]:
        # Re-home each canned candidate onto each authorized target.
        out: list[CandidateFinding] = []
        for t in targets:
            for c in self._candidates:
                out.append(
                    CandidateFinding(
                        title=c.title,
                        severity=c.severity,
                        asset=t.target,
                        confirmed=c.confirmed,
                        evidence=dict(c.evidence),
                        signature=c.signature,
                    )
                )
        return out


class RecordingLimiter:
    def __init__(self) -> None:
        self.acquired = 0

    async def acquire(self, n: int = 1) -> None:
        self.acquired += n


@pytest.fixture
def audit() -> InMemoryAuditSink:
    return InMemoryAuditSink()


@pytest.fixture
def findings() -> InMemoryFindingStore:
    return InMemoryFindingStore()


@pytest.fixture
def limiter() -> RecordingLimiter:
    return RecordingLimiter()
