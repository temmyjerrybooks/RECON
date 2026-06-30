"""The gated active-recon runner — the chassis Phase 6 exploitation reuses.

This is the ONE place active capability is allowed to contact a target, and it is
bound to the authorization record. For EVERY candidate target, in order:

  1. authorize_active_test(scope, target, test_type)  ← per target; exclusions win;
     fail-closed on inactive scope / out-of-window / malformed pattern.
  2. on DENY  → the target is dropped, NOT contacted, and a DENY is written to audit.
  3. on ALLOW → take a rate-limit token (stay inside the RoE's req/min), then the
     target joins the authorized set and an ALLOW is written to audit.

Only the authorized set is handed to the tool. Then: run → parse → write the
observations (a PRESENCE-attesting source, so they enrich the graph and are ready
to drive liveness) → write a result row to audit. A non-zero/timed-out tool run
yields zero observations (fail closed), never an exception.

Safety property the tests assert directly: a denied target's host NEVER appears in
any argv the executor was asked to run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Optional, Protocol

from asset_graph import AssetGraphWriter
from asset_graph.store import AssetStore
from scope_engine import ScopeRecord, authorize_active_test

from audit import AuditSink

from .base import ActiveTool
from .executor import Executor
from .ratelimit import NullRateLimiter


class Limiter(Protocol):
    async def acquire(self, n: int = 1) -> None: ...


@dataclass
class ActiveRunResult:
    tool: str
    requested: int
    allowed: list[str] = field(default_factory=list)
    denied: list[tuple[str, str]] = field(default_factory=list)  # (target, reason)
    observations: int = 0
    ran: bool = False
    returncode: Optional[int] = None


class GatedActiveRunner:
    def __init__(
        self,
        *,
        scope: ScopeRecord,
        store: AssetStore,
        audit: AuditSink,
        executor: Executor,
        rate_limiter: Optional[Limiter] = None,
        actor: str = "system:worker",
    ) -> None:
        self._scope = scope
        self._writer = AssetGraphWriter(store)
        self._audit = audit
        self._executor = executor
        self._limiter: Limiter = rate_limiter or NullRateLimiter()
        self._actor = actor

    async def run(
        self,
        tool: ActiveTool,
        targets: list[str],
        *,
        organization_id: str,
        engagement_id: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> ActiveRunResult:
        now = now or datetime.now(timezone.utc)
        scope_action = f"active.{tool.spec.name}.scope"
        allowed: list[str] = []
        denied: list[tuple[str, str]] = []

        # ---- per-target gate (the hard line) --------------------------------
        for target in targets:
            decision = authorize_active_test(self._scope, target, tool.spec.test_type, now=now)
            if not decision.allowed:
                denied.append((target, decision.reason))
                await self._audit.record(
                    actor=self._actor,
                    engagement_id=engagement_id,
                    action=scope_action,
                    target=target,
                    decision="deny",
                    reason=decision.reason,
                )
                continue
            # Inside the cap the engagement signed for.
            await self._limiter.acquire()
            allowed.append(target)
            await self._audit.record(
                actor=self._actor,
                engagement_id=engagement_id,
                action=scope_action,
                target=target,
                decision="allow",
                reason=decision.reason,
            )

        if not allowed:
            return ActiveRunResult(tool.spec.name, len(targets), allowed, denied, ran=False)

        # ---- run the tool against ONLY the authorized set -------------------
        total_observations = 0
        last_returncode: Optional[int] = None
        for batch in _chunks(allowed, tool.spec.batch_size):
            inv = tool.build_invocation(batch)
            result = await self._executor.run(inv.argv, timeout=tool.spec.timeout, stdin=inv.stdin)
            last_returncode = result.returncode
            observations = (
                tool.parse(result, organization_id=organization_id, engagement_id=engagement_id)
                if result.ok
                else []
            )
            for obs in observations:
                await self._writer.upsert_observation(obs)
            total_observations += len(observations)

            await self._audit.record(
                actor=self._actor,
                engagement_id=engagement_id,
                action=f"active.{tool.spec.name}.run",
                reason=f"ran on {len(batch)} authorized target(s)",
                detail={
                    "returncode": result.returncode,
                    "timed_out": result.timed_out,
                    "observations": len(observations),
                    "denied": len(denied),
                    "targets": batch,
                },
            )
        return ActiveRunResult(
            tool.spec.name,
            len(targets),
            allowed,
            denied,
            observations=total_observations,
            ran=True,
            returncode=last_returncode,
        )


def _chunks(items: list[str], batch_size: Optional[int]) -> Iterable[list[str]]:
    if batch_size is None or batch_size <= 0:
        yield items
        return
    for i in range(0, len(items), batch_size):
        yield items[i : i + batch_size]
