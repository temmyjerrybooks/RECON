"""The RoE-gated authorization for active testing — the Phase-6 chokepoint.

Layered on top of the Phase-5 scope gate: scope decides whether a TARGET may be
touched at all; the RoE decides whether an ACTION (this module, this intensity,
these capabilities) is permitted. Both must pass, and any miss DENIES (fail closed).

Order (any failure -> deny, with a reason for audit):
  1. an authorization record must exist  (no scope OR no RoE -> deny everything)
  2. target must be in scope             (active, in-window, included, not excluded)
  3. RoE permits the module's test type
  4. module intensity is within the RoE dial   (DESTRUCTIVE needs explicit opt-in)
  5. every capability the module requires is explicitly granted by the RoE
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from scope_engine import Decision, ScopeRecord, is_in_scope

from .base import ModuleSpec
from .roe import RulesOfEngagement


def authorize_test_action(
    scope: Optional[ScopeRecord],
    roe: Optional[RulesOfEngagement],
    target: str,
    module: ModuleSpec,
    *,
    now: Optional[datetime] = None,
) -> Decision:
    # 1. No authorization record -> no autonomous testing. Fail closed.
    if scope is None or roe is None:
        return Decision(False, "no authorization record (scope/RoE missing) — denied")

    # 2. Target must be authorized by the scope (active, in-window, in-scope).
    base = is_in_scope(scope, target, now=now)
    if not base.allowed:
        return base

    # 3. RoE must permit this test type.
    if not roe.permits_test_type(module.test_type):
        return Decision(
            False, f"test type '{module.test_type}' not permitted by the RoE", base.matched
        )

    # 4. Module intensity must be within the dial (DESTRUCTIVE => explicit opt-in).
    if not roe.permits_intensity(module.intensity):
        return Decision(
            False,
            f"intensity {module.intensity.name} exceeds RoE max "
            f"{roe.max_intensity.name} — not opted in",
            base.matched,
        )

    # 5. Every capability the module requires must be explicitly granted.
    missing = sorted(c.value for c in module.capabilities if not roe.grants(c))
    if missing:
        return Decision(
            False, f"RoE has not granted required capability/ies: {', '.join(missing)}", base.matched
        )

    return Decision(
        True, f"authorized ({base.reason}); RoE permits module '{module.name}'", base.matched
    )
