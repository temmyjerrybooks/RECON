"""Finding lifecycle — the state machine the operator drives a finding through.

States mirror the `findings.status` values exactly (db/002). Phase 6 mints findings
as VALIDATED; the operator advances them. Transitions are a small, explicit graph so
the API/portal can validate a status change deterministically (and reject illegal
ones) rather than letting any status flip to any other.
"""
from __future__ import annotations

from enum import Enum


class LifecycleState(str, Enum):
    OPEN = "open"
    TRIAGED = "triaged"
    VALIDATED = "validated"
    REPORTED = "reported"
    RESOLVED = "resolved"


# Allowed forward (and a few deliberate backward) transitions.
_ALLOWED: dict[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.OPEN: frozenset({LifecycleState.TRIAGED, LifecycleState.VALIDATED, LifecycleState.RESOLVED}),
    LifecycleState.TRIAGED: frozenset({LifecycleState.VALIDATED, LifecycleState.RESOLVED}),
    LifecycleState.VALIDATED: frozenset({LifecycleState.TRIAGED, LifecycleState.REPORTED, LifecycleState.RESOLVED}),
    LifecycleState.REPORTED: frozenset({LifecycleState.VALIDATED, LifecycleState.RESOLVED}),
    # a resolved issue can reappear (regression) -> back to validated
    LifecycleState.RESOLVED: frozenset({LifecycleState.VALIDATED}),
}


def can_transition(current: str, target: str) -> bool:
    """True iff `current -> target` is a permitted status change."""
    try:
        c, t = LifecycleState(current), LifecycleState(target)
    except ValueError:
        return False
    return t in _ALLOWED.get(c, frozenset())


def next_states(current: str) -> list[str]:
    try:
        c = LifecycleState(current)
    except ValueError:
        return []
    return sorted(s.value for s in _ALLOWED.get(c, frozenset()))
