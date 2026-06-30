"""Exploit/test module contract.

A module wraps an established offensive tool (nuclei incl. exploit templates,
sqlmap, …) as testable halves — same fetch/parse split as the passive collectors
and active-recon tools:

  * `build_invocation(targets)` — the exact command to run against an ALREADY-GATED
    batch of targets (argv + optional stdin). No scope/RoE decisions here.
  * `parse(result, targets)` — pure: tool output -> `CandidateFinding`s. A candidate
    is `confirmed` only when the tool actually validated the issue (matcher fired).

`spec` declares what the module IS, so the RoE gate (`testing.authz`) can decide
whether the engagement permits it BEFORE it runs:
  * `intensity`           — SAFE / INTRUSIVE / DESTRUCTIVE
  * `capabilities`        — EXPLOITATION / PERSISTENCE / LATERAL_MOVEMENT it requires
  * `requires_cleanup`    — must be True for any module using PERSISTENCE or
                            LATERAL_MOVEMENT (footholds must be removable + logged).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

from recon.active.executor import CommandResult

from .models import CandidateFinding, TestTarget
from .roe import Capability, TestIntensity


@dataclass(frozen=True)
class ModuleSpec:
    name: str
    source: str  # provenance tag stamped on findings
    test_type: str  # gated against scope + RoE allowed_test_types
    intensity: TestIntensity = TestIntensity.SAFE
    capabilities: frozenset[Capability] = field(default_factory=frozenset)
    requires_cleanup: bool = False
    timeout: float = 300.0
    # None means one bulk tool run for all authorized targets. Single-target
    # wrappers such as sqlmap and Metasploit checks set this to 1.
    batch_size: Optional[int] = None

    def __post_init__(self) -> None:
        # Hard limit (§1.C): anything that establishes a foothold or pivots MUST be
        # removable. Refuse to construct a persistence/lateral module that isn't.
        footprint = {Capability.PERSISTENCE, Capability.LATERAL_MOVEMENT}
        if self.capabilities & footprint and not self.requires_cleanup:
            raise ValueError(
                f"module '{self.name}' uses persistence/lateral movement but does not "
                "declare requires_cleanup — footholds must be removable + logged (§1.C)"
            )


@dataclass(frozen=True)
class ToolInvocation:
    argv: list[str]
    stdin: Optional[str] = None


class ExploitModule(ABC):
    spec: ModuleSpec

    def applies_to(self, target: TestTarget) -> bool:
        """Whether this module is relevant to a target. Default: yes. Override to
        scope by asset kind / advertised tech / open ports."""
        return True

    @abstractmethod
    def build_invocation(self, targets: list[TestTarget]) -> ToolInvocation:
        """Command to run against the AUTHORIZED `targets`. No gating here."""

    @abstractmethod
    def parse(
        self, result: CommandResult, targets: list[TestTarget]
    ) -> list[CandidateFinding]:
        """Pure parse of tool output -> candidate findings. No process/network."""
