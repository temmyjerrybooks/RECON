"""Monitoring — the diff / liveness loop ("first to know").

Detects NEW / CHANGED / REMOVED across collection runs and maintains is_live.
Liveness is RUN-DRIVEN: it changes only on a run that completed successfully, so a
source outage can't masquerade as the surface disappearing. See diff.py.
"""
from .diff import DiffEngine
from .models import ChangeEvent, ChangeType, CollectionRun, RunStatus, material_diff

__all__ = [
    "DiffEngine",
    "ChangeEvent",
    "ChangeType",
    "CollectionRun",
    "RunStatus",
    "material_diff",
]
