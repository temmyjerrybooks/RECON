"""Risk engine — score findings, dedupe into ranked risks, persist the result.

`assess` is pure (score + group). `assess_and_persist` additionally writes each
finding's reproducible score + its group's canonical risk_key/occurrences back to
the findings table (idempotent UPDATE), so the portal can rank by risk and show
deduped groups.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional

from .dedup import group_risks, risk_key
from .models import FindingView, RiskItem
from .scoring import score_finding


class RiskStore(ABC):
    @abstractmethod
    async def persist(
        self,
        *,
        engagement_id: str,
        code: str,
        risk_score: int,
        risk_band: str,
        risk_rationale: str,
        risk_key: str,
        occurrences: int,
    ) -> None:
        ...


class InMemoryRiskStore(RiskStore):
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}

    async def persist(self, *, engagement_id, code, risk_score, risk_band, risk_rationale, risk_key, occurrences) -> None:
        self.rows[(engagement_id, code)] = {
            "risk_score": risk_score,
            "risk_band": risk_band,
            "risk_rationale": risk_rationale,
            "risk_key": risk_key,
            "occurrences": occurrences,
        }


class PostgresRiskStore(RiskStore):
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def persist(self, *, engagement_id, code, risk_score, risk_band, risk_rationale, risk_key, occurrences) -> None:
        await self._conn.execute(
            """
            UPDATE findings
               SET risk_score = $3, risk_band = $4, risk_rationale = $5,
                   risk_key = $6, occurrences = $7
             WHERE engagement_id = $1 AND code = $2
            """,
            engagement_id,
            code,
            risk_score,
            risk_band,
            risk_rationale,
            risk_key,
            occurrences,
        )


class RiskEngine:
    def __init__(self, store: Optional[RiskStore] = None) -> None:
        self._store = store

    def assess(self, findings: list[FindingView], *, now: Optional[datetime] = None) -> list[RiskItem]:
        """Score + dedupe into ranked RiskItems. Pure."""
        scored = [(fv, score_finding(fv, now=now)) for fv in findings]
        return group_risks(scored)

    async def assess_and_persist(
        self, findings: list[FindingView], *, engagement_id: str, now: Optional[datetime] = None
    ) -> list[RiskItem]:
        scored = [(fv, score_finding(fv, now=now)) for fv in findings]
        items = group_risks(scored)
        if self._store is not None:
            occ_by_key = {it.risk_key: it.occurrences for it in items}
            for fv, sc in scored:
                rk = risk_key(fv)
                await self._store.persist(
                    engagement_id=engagement_id,
                    code=fv.code,
                    risk_score=sc.score,
                    risk_band=sc.band.value,
                    risk_rationale=sc.rationale,
                    risk_key=rk,
                    occurrences=occ_by_key[rk],
                )
        return items
