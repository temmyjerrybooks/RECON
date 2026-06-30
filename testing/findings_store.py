"""Finding persistence — validated, evidence-backed issues.

Idempotent by design: upsert on (engagement_id, dedupe_key) so re-running the
orchestrator refreshes a finding in place instead of stacking duplicates, and does
NOT reset operator-advanced lifecycle `status` (validated -> reported -> resolved).
New findings land as 'validated' (Phase 6 only writes confirmed exploits).
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Any, Optional

from .models import Finding


def finding_code(dedupe_key: str, *, year: int) -> str:
    """Deterministic, human-ish code stable across re-runs (so a finding keeps its
    id). Derived from the dedupe key, not a counter."""
    digest = hashlib.sha1(dedupe_key.encode("utf-8")).hexdigest()[:6].upper()
    return f"F-{year}-{digest}"


class FindingStore(ABC):
    @abstractmethod
    async def upsert(
        self, *, organization_id: str, engagement_id: str, finding: Finding
    ) -> None:
        """Insert/update a finding idempotently on (engagement_id, dedupe_key);
        must not overwrite operator-advanced `status`."""


class InMemoryFindingStore(FindingStore):
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}

    async def upsert(
        self, *, organization_id: str, engagement_id: str, finding: Finding
    ) -> None:
        key = (engagement_id, finding.dedupe_key)
        existing = self.rows.get(key)
        status = existing["status"] if existing else "validated"
        self.rows[key] = {
            "organization_id": organization_id,
            "engagement_id": engagement_id,
            "code": finding.code,
            "severity": finding.severity.value,
            "title": finding.title,
            "asset": finding.asset,
            "module": finding.module,
            "evidence": dict(finding.evidence),
            "validated": finding.validated,
            "dedupe_key": finding.dedupe_key,
            "status": status,
        }

    def all(self) -> list[dict[str, Any]]:
        return list(self.rows.values())


class PostgresFindingStore(FindingStore):
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def upsert(
        self, *, organization_id: str, engagement_id: str, finding: Finding
    ) -> None:
        import json

        await self._conn.execute(
            """
            INSERT INTO findings
                (organization_id, engagement_id, code, severity, title, asset,
                 status, module, evidence, validated, dedupe_key)
            VALUES ($1, $2, $3, $4, $5, $6, 'validated', $7, $8::jsonb, $9, $10)
            ON CONFLICT (engagement_id, dedupe_key) WHERE dedupe_key IS NOT NULL
            DO UPDATE SET
                severity  = EXCLUDED.severity,
                title     = EXCLUDED.title,
                asset     = EXCLUDED.asset,
                module    = EXCLUDED.module,
                evidence  = EXCLUDED.evidence,
                validated = EXCLUDED.validated
                -- NB: status, code, found_at preserved (operator lifecycle stays).
            """,
            organization_id,
            engagement_id,
            finding.code,
            finding.severity.value,
            finding.title,
            finding.asset,
            finding.module,
            json.dumps(finding.evidence),
            finding.validated,
            finding.dedupe_key,
        )
