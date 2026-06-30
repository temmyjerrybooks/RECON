"""Triage queue — build, rank, dedupe, and persist signals.

`build_triage` runs the scorers + CVE correlation over a snapshot of inventory and
returns a deduped, ranked list of hypotheses (highest score first). The same
`dedupe_key` is never emitted twice (the strongest wins), so one asset doesn't
stack into multiple near-identical rows.

Persistence is idempotent BY DESIGN: re-scoring upserts in place on
`(organization_id, dedupe_key)` and DOES NOT reset `status`. An operator who has
moved a signal to 'investigating' or 'dismissed' keeps that decision across
re-scores — the ranking refreshes without the queue churning.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from .correlation import correlate_cve
from .feeds import CveFeed
from .models import AssetView, ChangeView, ScoredSignal
from .signals import score_asset, score_change


async def build_triage(
    assets: list[AssetView],
    changes: Optional[list[ChangeView]] = None,
    *,
    now: Optional[Any] = None,
    cve_feed: Optional[CveFeed] = None,
) -> list[ScoredSignal]:
    """Score assets + changes (+ optional CVE join) -> deduped, ranked signals."""
    signals: list[ScoredSignal] = []
    for av in assets:
        s = score_asset(av, now=now)
        if s is not None:
            signals.append(s)
    for cv in changes or []:
        s = score_change(cv, now=now)
        if s is not None:
            signals.append(s)
    if cve_feed is not None:
        signals.extend(await correlate_cve(assets, cve_feed))

    best: dict[str, ScoredSignal] = {}
    for s in signals:
        cur = best.get(s.dedupe_key)
        if cur is None or (s.score, s.dedupe_key) > (cur.score, cur.dedupe_key):
            best[s.dedupe_key] = s
    return sorted(best.values(), key=lambda s: (-s.score, s.asset, s.dedupe_key))


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


class TriageStore(ABC):
    @abstractmethod
    async def upsert(
        self, *, organization_id: str, engagement_id: Optional[str], signal: ScoredSignal
    ) -> None:
        """Insert or update a signal idempotently on (organization_id, dedupe_key).
        Must NOT overwrite an existing row's operator-set `status`."""


async def persist_triage(
    store: TriageStore,
    *,
    organization_id: str,
    engagement_id: Optional[str],
    signals: list[ScoredSignal],
) -> int:
    for s in signals:
        await store.upsert(organization_id=organization_id, engagement_id=engagement_id, signal=s)
    return len(signals)


class InMemoryTriageStore(TriageStore):
    """Dict-backed triage store for tests. Keyed by (org, dedupe_key)."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}

    async def upsert(
        self, *, organization_id: str, engagement_id: Optional[str], signal: ScoredSignal
    ) -> None:
        key = (organization_id, signal.dedupe_key)
        existing = self.rows.get(key)
        status = existing["status"] if existing else "queued"  # preserve operator state
        self.rows[key] = {
            "organization_id": organization_id,
            "engagement_id": engagement_id,
            "signal": signal.score,
            "severity_class": signal.severity_class.value,
            "headline": signal.headline,
            "rationale": signal.rationale,
            "asset": signal.asset,
            "signal_kind": signal.kind,
            "confidence": signal.confidence,
            "evidence": dict(signal.evidence),
            "asset_id": signal.asset_id,
            "dedupe_key": signal.dedupe_key,
            "status": status,
        }

    def queue(self, organization_id: str) -> list[dict[str, Any]]:
        active = [
            r
            for (org, _), r in self.rows.items()
            if org == organization_id and r["status"] in ("queued", "investigating")
        ]
        return sorted(active, key=lambda r: (-r["signal"], r["asset"], r["dedupe_key"]))


class PostgresTriageStore(TriageStore):
    """asyncpg-backed triage store. Upsert is idempotent on (organization_id,
    dedupe_key); status is preserved across re-scores (see module docstring)."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def upsert(
        self, *, organization_id: str, engagement_id: Optional[str], signal: ScoredSignal
    ) -> None:
        import json

        await self._conn.execute(
            """
            INSERT INTO triage_signals
                (organization_id, engagement_id, signal, severity_class, headline,
                 rationale, asset, signal_kind, confidence, evidence, asset_id, dedupe_key)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11, $12)
            ON CONFLICT (organization_id, dedupe_key) WHERE dedupe_key IS NOT NULL
            DO UPDATE SET
                signal         = EXCLUDED.signal,
                severity_class = EXCLUDED.severity_class,
                headline       = EXCLUDED.headline,
                rationale      = EXCLUDED.rationale,
                asset          = EXCLUDED.asset,
                signal_kind    = EXCLUDED.signal_kind,
                confidence     = EXCLUDED.confidence,
                evidence       = EXCLUDED.evidence,
                asset_id       = EXCLUDED.asset_id,
                engagement_id  = EXCLUDED.engagement_id
                -- NB: status intentionally NOT updated — preserve operator triage state.
            """,
            organization_id,
            engagement_id,
            signal.score,
            signal.severity_class.value,
            signal.headline,
            signal.rationale,
            signal.asset,
            signal.kind,
            signal.confidence,
            json.dumps(signal.evidence),
            signal.asset_id,
            signal.dedupe_key,
        )
