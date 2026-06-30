"""The automated exploitation orchestrator - autonomous within the RoE.

Iterates the in-scope surface and drives test/exploit modules with no per-action
human approval. The engagement's RoE is the standing authorization. For every
(module, target), it re-checks scope + RoE, and only the authorized batch reaches
the tool. Confirmed candidates become validated findings with redacted evidence;
allow, deny, run, and finding events are written to immutable audit.

Fail closed: no scope or no RoE denies every action. A non-confirmed candidate is
a lead, never a finding. A failed tool run yields zero findings.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Optional, Protocol

from audit import AuditSink
from recon.active.executor import Executor
from recon.active.ratelimit import NullRateLimiter
from scope_engine import ScopeRecord

from .authz import authorize_test_action
from .base import ExploitModule, ModuleSpec
from .findings_store import FindingStore, finding_code
from .models import CandidateFinding, Finding, TestTarget, redact_evidence
from .roe import RulesOfEngagement


class Limiter(Protocol):
    async def acquire(self, n: int = 1) -> None: ...


@dataclass
class OrchestrationResult:
    considered: int = 0  # (module x applicable target) pairs evaluated
    allowed: int = 0
    denied: int = 0
    findings: int = 0
    by_module: dict[str, int] = field(default_factory=dict)
    denials: list[tuple[str, str, str]] = field(default_factory=list)  # module, target, reason


class ExploitOrchestrator:
    def __init__(
        self,
        *,
        scope: Optional[ScopeRecord],
        roe: Optional[RulesOfEngagement],
        audit: AuditSink,
        executor: Executor,
        finding_store: FindingStore,
        rate_limiter: Optional[Limiter] = None,
        actor: str = "system:worker",
    ) -> None:
        self._scope = scope
        self._roe = roe
        self._audit = audit
        self._executor = executor
        self._findings = finding_store
        self._limiter: Limiter = rate_limiter or NullRateLimiter()
        self._actor = actor

    async def run(
        self,
        modules: list[ExploitModule],
        targets: list[TestTarget],
        *,
        organization_id: str,
        engagement_id: str,
        now: Optional[datetime] = None,
    ) -> OrchestrationResult:
        now = now or datetime.now(timezone.utc)
        result = OrchestrationResult()

        for module in modules:
            spec = module.spec
            gate_action = f"test.{spec.name}.gate"
            allowed_targets: list[TestTarget] = []

            for t in targets:
                if not module.applies_to(t):
                    continue
                result.considered += 1
                decision = authorize_test_action(self._scope, self._roe, t.target, spec, now=now)
                if not decision.allowed:
                    result.denied += 1
                    result.denials.append((spec.name, t.target, decision.reason))
                    await self._audit.record(
                        actor=self._actor,
                        engagement_id=engagement_id,
                        action=gate_action,
                        target=t.target,
                        decision="deny",
                        reason=decision.reason,
                        detail={"module": spec.name, "intensity": spec.intensity.name},
                    )
                    continue

                await self._limiter.acquire()
                result.allowed += 1
                allowed_targets.append(t)
                await self._audit.record(
                    actor=self._actor,
                    engagement_id=engagement_id,
                    action=gate_action,
                    target=t.target,
                    decision="allow",
                    reason=decision.reason,
                    detail={"module": spec.name},
                )

            if not allowed_targets:
                continue

            for batch in _chunks(allowed_targets, spec.batch_size):
                inv = module.build_invocation(batch)
                cmd = await self._executor.run(inv.argv, timeout=spec.timeout, stdin=inv.stdin)
                candidates = module.parse(cmd, batch) if cmd.ok else []
                await self._audit.record(
                    actor=self._actor,
                    engagement_id=engagement_id,
                    action=f"test.{spec.name}.run",
                    reason=f"ran on {len(batch)} authorized target(s)",
                    detail={
                        "returncode": cmd.returncode,
                        "timed_out": cmd.timed_out,
                        "candidates": len(candidates),
                        "targets": [t.target for t in batch],
                    },
                )

                for cand in candidates:
                    if not cand.confirmed:
                        continue
                    finding = self._build_finding(cand, spec, now)
                    await self._findings.upsert(
                        organization_id=organization_id,
                        engagement_id=engagement_id,
                        finding=finding,
                    )
                    result.findings += 1
                    result.by_module[spec.name] = result.by_module.get(spec.name, 0) + 1
                    await self._audit.record(
                        actor=self._actor,
                        engagement_id=engagement_id,
                        action=f"test.{spec.name}.finding",
                        target=cand.asset,
                        decision="allow",
                        reason=f"validated: {cand.title}",
                        detail={"code": finding.code, "severity": finding.severity.value},
                    )

        return result

    def _build_finding(self, cand: CandidateFinding, spec: ModuleSpec, now: datetime) -> Finding:
        dedupe_key = f"{spec.name}:{cand.signature or cand.title}:{cand.asset}"
        return Finding(
            code=finding_code(dedupe_key, year=now.year),
            severity=cand.severity,
            title=cand.title,
            asset=cand.asset,
            module=spec.source,
            evidence=redact_evidence(cand.evidence),
            dedupe_key=dedupe_key,
            validated=True,
        )


def _chunks(items: list[TestTarget], batch_size: Optional[int]) -> Iterable[list[TestTarget]]:
    if batch_size is None or batch_size <= 0:
        yield items
        return
    for i in range(0, len(items), batch_size):
        yield items[i : i + batch_size]
