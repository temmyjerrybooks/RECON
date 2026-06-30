"""Turn a posted authorization form into the persisted, canonical scope the gate
enforces.

Flow:  raw form --(adapter)--> ScopeRecord --(this module)--> scope_records +
scope_targets + authorization_sources, which is exactly what `is_in_scope()`
reads. So a scope posted here enforces immediately, with no second source of
truth. The engagement id is always taken from the URL (passed in), never from the
form body — a scope can't be aimed at another engagement.

Posting a new scope DEACTIVATES the engagement's prior active scope records (the
new one is authoritative) — a clean replacement, all inside one transaction.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from scope_engine import BountyPolicyAdapter, ClientLetterAdapter, ScopeRecord

_ADAPTERS = {
    "client_letter": (ClientLetterAdapter, "client_letter_v1"),
    "bounty_policy": (BountyPolicyAdapter, "bounty_policy_v1"),
}


class ScopeSubmissionError(ValueError):
    """Raised when a submitted form can't be normalized into a valid scope."""


def parse_submission(source_kind: str, form: dict[str, Any], engagement_id: str) -> ScopeRecord:
    """Dispatch to the matching adapter, forcing the engagement id from the URL."""
    entry = _ADAPTERS.get(source_kind)
    if entry is None:
        raise ScopeSubmissionError(f"unknown scope source kind: {source_kind!r}")
    adapter_cls, _label = entry
    merged = {**form, "engagement_id": engagement_id}
    try:
        record = adapter_cls().parse(merged)
    except (ValueError, KeyError, TypeError) as exc:
        raise ScopeSubmissionError(str(exc)) from exc
    if not record.includes:
        raise ScopeSubmissionError("scope must contain at least one in-scope target")
    return record


def adapter_label(source_kind: str) -> str:
    entry = _ADAPTERS.get(source_kind)
    return entry[1] if entry else source_kind


async def persist_scope(
    conn: Any,
    *,
    engagement_id: str,
    source_kind: str,
    record: ScopeRecord,
) -> str:
    """Persist the canonical record (replace any prior active scope). Returns the
    new scope_record id. Caller runs this inside its tenant transaction so RLS
    applies and the write is atomic with the rest of the request."""
    prov = record.provenance or {}
    auth_src_id = await conn.fetchval(
        """
        INSERT INTO authorization_sources
            (engagement_id, kind, raw_document_uri, raw_document_sha256,
             parsed_by_adapter, parsed_at)
        VALUES ($1, $2::auth_source_kind, $3, $4, $5, $6)
        RETURNING id
        """,
        engagement_id,
        source_kind,
        prov.get("raw_document_uri"),
        prov.get("sha256") or prov.get("raw_document_sha256"),
        adapter_label(source_kind),
        datetime.now(timezone.utc),
    )

    # The new scope is authoritative — retire the engagement's prior active scope(s).
    await conn.execute(
        "UPDATE scope_records SET is_active = false WHERE engagement_id = $1 AND is_active",
        engagement_id,
    )

    win = record.testing_window
    scope_id = await conn.fetchval(
        """
        INSERT INTO scope_records
            (engagement_id, authorization_source_id, allowed_test_types,
             max_requests_per_minute, testing_window, is_active)
        VALUES ($1, $2, $3::text[], $4,
                CASE WHEN $5::timestamptz IS NULL THEN NULL
                     ELSE tstzrange($5, $6, '[)') END,
                $7)
        RETURNING id
        """,
        engagement_id,
        auth_src_id,
        list(record.allowed_test_types),
        record.max_requests_per_minute,
        win.start if win else None,
        win.end if win else None,
        record.is_active,
    )

    for t in record.targets:
        await conn.execute(
            """
            INSERT INTO scope_targets
                (scope_record_id, disposition, match_type, pattern, note)
            VALUES ($1, $2::scope_disposition, $3::match_kind, $4, $5)
            """,
            scope_id,
            t.disposition.value,
            t.match_type.value,
            t.pattern,
            t.note or None,
        )
    return str(scope_id)
