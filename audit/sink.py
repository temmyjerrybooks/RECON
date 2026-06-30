"""Audit sink — append-only writer over `audit_log` (db/001).

Narrow interface so workers depend on `AuditSink`, not asyncpg. The Postgres impl
only ever INSERTs (UPDATE/DELETE are revoked + blocked by the 001 trigger), so the
log is immutable end-to-end. Never put secrets/raw credentials in `detail` (§1.C).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional


class AuditSink(ABC):
    @abstractmethod
    async def record(
        self,
        *,
        actor: str,
        engagement_id: Optional[str],
        action: str,
        target: Optional[str] = None,
        decision: Optional[str] = None,  # 'allow' | 'deny' | None
        reason: Optional[str] = None,
        detail: Optional[dict[str, Any]] = None,
    ) -> None:
        """Append one immutable audit row."""


class InMemoryAuditSink(AuditSink):
    """List-backed sink for tests/dry-runs."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    async def record(
        self,
        *,
        actor: str,
        engagement_id: Optional[str],
        action: str,
        target: Optional[str] = None,
        decision: Optional[str] = None,
        reason: Optional[str] = None,
        detail: Optional[dict[str, Any]] = None,
    ) -> None:
        self.entries.append(
            {
                "actor": actor,
                "engagement_id": engagement_id,
                "action": action,
                "target": target,
                "decision": decision,
                "reason": reason,
                "detail": dict(detail or {}),
            }
        )

    # --- test/inspection helpers ---------------------------------------------
    def with_decision(self, decision: str) -> list[dict[str, Any]]:
        return [e for e in self.entries if e.get("decision") == decision]

    def targets_with_decision(self, decision: str) -> set[str]:
        return {e["target"] for e in self.with_decision(decision) if e.get("target")}


class PostgresAuditSink(AuditSink):
    """asyncpg-backed append-only writer. INSERT only (immutability enforced by the
    grants + the 001 append-only trigger)."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def record(
        self,
        *,
        actor: str,
        engagement_id: Optional[str],
        action: str,
        target: Optional[str] = None,
        decision: Optional[str] = None,
        reason: Optional[str] = None,
        detail: Optional[dict[str, Any]] = None,
    ) -> None:
        import json

        await self._conn.execute(
            """
            INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason, detail)
            VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb)
            """,
            actor,
            engagement_id,
            action,
            target,
            decision,
            reason,
            json.dumps(detail or {}),
        )
