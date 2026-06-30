"""Rules of Engagement — the potency dial, enforced in code.

The RoE is what the operator sets ONCE per engagement (not per click). Within it
the platform acts autonomously; outside it, every action is denied. The dangerous
capabilities are OFF by default and require EXPLICIT opt-in — that asymmetry is the
§1.C hard limit made executable:

  * `max_intensity` — how disruptive a module may be. DESTRUCTIVE/DoS modules run
    ONLY when the engagement signed for DESTRUCTIVE.
  * `capabilities` — explicit opt-ins for EXPLOITATION, PERSISTENCE, LATERAL_MOVEMENT.
    A module that needs one but isn't granted it is denied.

There is deliberately NO capability for self-propagation: worms/self-spreading
payloads are not modelled and not buildable here (§1.C). Persistence and lateral
movement, where opted in, must be removable + logged — modules that use them are
required to declare `requires_cleanup` (see testing.base).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Optional


class TestIntensity(IntEnum):
    """How disruptive an action is. Ordered so `<=` expresses 'within the dial'."""

    __test__ = False  # not a pytest test class

    SAFE = 0          # passive checks / non-intrusive matchers — default safe
    INTRUSIVE = 1     # active probing that could perturb a target
    DESTRUCTIVE = 2   # DoS / data-destructive — explicit opt-in only


class Capability(str, Enum):
    """Dangerous capabilities a module may require — each an explicit RoE opt-in.

    NOTE: there is no SELF_PROPAGATION member by design. Worm/self-spreading
    behaviour is a hard 'no' (§1.C) and is not representable in this model.
    """

    EXPLOITATION = "exploitation"          # actually exploit, not merely detect
    PERSISTENCE = "persistence"            # establish a foothold (removable + logged)
    LATERAL_MOVEMENT = "lateral_movement"  # pivot (removable + logged)


@dataclass(frozen=True)
class RulesOfEngagement:
    """The operator-signed authorization dial for an engagement's active testing."""

    allowed_test_types: frozenset[str] = frozenset()
    max_intensity: TestIntensity = TestIntensity.SAFE
    capabilities: frozenset[Capability] = frozenset()
    # Mirror of the engagement's coarse 0..4 dial, for display/provenance.
    level: Optional[int] = None

    def permits_test_type(self, test_type: str) -> bool:
        return test_type in self.allowed_test_types

    def permits_intensity(self, intensity: TestIntensity) -> bool:
        return intensity <= self.max_intensity

    def grants(self, capability: Capability) -> bool:
        return capability in self.capabilities

    @classmethod
    def from_level(cls, level: int, allowed_test_types: frozenset[str]) -> "RulesOfEngagement":
        """Map the engagement's 0..4 dial to a conservative RoE. EXPLOITATION turns
        on at 3; DESTRUCTIVE only at 4 (signing for level 4 IS the destructive
        opt-in). PERSISTENCE / LATERAL_MOVEMENT are NEVER granted by level — they
        require an explicit, separate opt-in, because they leave a footprint.
        """
        level = max(0, min(4, int(level)))
        intensity = TestIntensity.SAFE
        caps: set[Capability] = set()
        if level >= 2:
            intensity = TestIntensity.INTRUSIVE
        if level >= 3:
            caps.add(Capability.EXPLOITATION)
        if level >= 4:
            intensity = TestIntensity.DESTRUCTIVE
        return cls(
            allowed_test_types=frozenset(allowed_test_types),
            max_intensity=intensity,
            capabilities=frozenset(caps),
            level=level,
        )
