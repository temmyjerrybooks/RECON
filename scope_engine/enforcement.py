"""Enforcement — the single chokepoint.

is_in_scope() is what every active capability must call before touching a target.
Order of checks (any failure => deny, fail closed):

  1. scope must be active
  2. if a testing window is set, `now` must fall inside it
  3. if ANY exclusion matches -> deny  (exclusions always win)
  4. at least one inclusion must match -> allow
  5. otherwise -> deny

Active *testing* additionally requires the test type to be permitted by the scope.
Every Decision carries a reason string so the caller can write it to audit_log.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .matching import matches
from .models import Decision, ScopeRecord, ScopeTarget


def is_in_scope(scope: ScopeRecord, target: str, *, now: Optional[datetime] = None) -> Decision:
    now = now or datetime.now(timezone.utc)

    if not target or not target.strip():
        return Decision(False, "empty target")

    if not scope.is_active:
        return Decision(False, "scope is not active")

    if scope.testing_window is not None and not scope.testing_window.contains(now):
        return Decision(False, "outside the authorized testing window")

    # Exclusions win unconditionally. Loose matching (anchored=False): an over-broad
    # exclusion only ever denies MORE, which fails safe.
    for t in scope.excludes:
        if matches(t.pattern, t.match_type, target, anchored=False):
            return Decision(False, f"target matches an exclusion ({t.pattern})", t)

    # Must hit at least one inclusion. STRICT matching (anchored=True): an inclusion
    # must describe the whole target, never merely occur within it — so a regex/glob
    # inclusion can't silently widen scope to a look-alike host.
    for t in scope.includes:
        if matches(t.pattern, t.match_type, target, anchored=True):
            return Decision(True, f"target authorized by inclusion ({t.pattern})", t)

    return Decision(False, "target is not within any authorized inclusion")


def authorize_active_test(
    scope: ScopeRecord, target: str, test_type: str, *, now: Optional[datetime] = None
) -> Decision:
    """Gate an active test: must be in scope AND the test type must be permitted."""
    base = is_in_scope(scope, target, now=now)
    if not base.allowed:
        return base
    if not scope.permits_test_type(test_type):
        return Decision(False, f"test type '{test_type}' not permitted by this scope", base.matched)
    return Decision(True, f"{base.reason}; test type '{test_type}' permitted", base.matched)
