"""Audit — the immutable record of every consequential action.

Per §1.C, the audit log is the operator's legal shield: evidence that each active
action was authorized. Every scope decision (allow AND deny), every tool launch,
every result is appended here and never mutated (the 001 trigger enforces
append-only at the DB level too).
"""
from .sink import AuditSink, InMemoryAuditSink, PostgresAuditSink

__all__ = ["AuditSink", "InMemoryAuditSink", "PostgresAuditSink"]
