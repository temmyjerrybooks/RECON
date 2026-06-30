"""Error taxonomy. Errors fail closed and carry enough context for the audit log.

Doctrine (§1.A): if a safety-critical operation cannot confirm authorization or
the validity of its inputs, it must DENY, not guess. `FailClosedError` is the
in-code expression of that — raising it is always safer than returning a value.
"""
from __future__ import annotations


class ReconPlatformError(Exception):
    """Base class for all platform errors."""


class FailClosedError(ReconPlatformError):
    """A safety-critical operation could not confirm it was authorized/valid.

    Callers at an enforcement boundary should treat this as DENY and audit it.
    """


class CanonicalizationError(ReconPlatformError):
    """An asset identity could not be normalized into a stable canonical key.

    Ingest refuses garbage rather than minting junk asset rows.
    """


class IngestError(ReconPlatformError):
    """The asset-graph write path could not complete an upsert."""
