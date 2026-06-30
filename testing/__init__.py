"""Automated active-testing & exploitation orchestration — RoE-gated (Phase 6).

Autonomous within the engagement's Rules of Engagement, denied outside it. Builds on
the Phase-5 chassis (Executor seam, rate limiter, audit sink) and the scope gate,
adding the RoE layer (intensity + capability opt-ins) and validated, evidence-backed
findings.

§1.C hard limits, enforced in code here:
  * authorized-scope only — no scope OR no RoE => every action denied (fail closed);
  * destructive/DoS modules run ONLY with an explicit DESTRUCTIVE opt-in;
  * EXPLOITATION / PERSISTENCE / LATERAL_MOVEMENT require explicit RoE capabilities;
  * NO self-propagation — worm/self-spreading behaviour is not modelled or buildable;
  * persistence/lateral footholds must be removable + logged (ModuleSpec.requires_cleanup);
  * a finding only exists once a module CONFIRMED it; evidence is redacted of secrets.
"""
from .authz import authorize_test_action
from .base import ExploitModule, ModuleSpec, ToolInvocation
from .findings_store import (
    FindingStore,
    InMemoryFindingStore,
    PostgresFindingStore,
    finding_code,
)
from .models import (
    CandidateFinding,
    Finding,
    Severity,
    TestTarget,
    normalize_severity,
    redact_evidence,
)
from .orchestrator import ExploitOrchestrator, OrchestrationResult
from .roe import Capability, RulesOfEngagement, TestIntensity

__all__ = [
    "authorize_test_action",
    "ExploitModule",
    "ModuleSpec",
    "ToolInvocation",
    "FindingStore",
    "InMemoryFindingStore",
    "PostgresFindingStore",
    "finding_code",
    "CandidateFinding",
    "Finding",
    "Severity",
    "TestTarget",
    "normalize_severity",
    "redact_evidence",
    "ExploitOrchestrator",
    "OrchestrationResult",
    "Capability",
    "RulesOfEngagement",
    "TestIntensity",
]
