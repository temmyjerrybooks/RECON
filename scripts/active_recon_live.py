"""Active-plane LIVE gated run — the real thing, on the active box.

Runs the REAL authorization gate + RoE rate limiter + nmap (the REAL
SubprocessExecutor) against an AUTHORIZED, SELF-OWNED scope (this box's loopback)
plus an out-of-scope target that MUST be denied and never contacted. Observations
land in the asset graph and an immutable audit row is written for every decision —
all through the least-privilege recon_app role with RLS enforced.

This is the proof the active plane only ever contacts authorized surface:
  * 127.0.0.1  (in scope)     -> nmap runs, open services become assets, audit ALLOW + run
  * 192.0.2.1  (NOT in scope) -> DENIED, never handed to any tool, audit DENY

Env (the provisioning step prints these):
  RECON_DATABASE_URL        recon_active login DSN (least-priv, NOBYPASSRLS)
  RECON_SELF_ORG_ID         org uuid of the self-owned engagement
  RECON_SELF_ENGAGEMENT_ID  engagement uuid
Optional: RECON_SELF_TARGET (default 127.0.0.1), RECON_DENY_TARGET (default 192.0.2.1)
"""
from __future__ import annotations

import asyncio
import os
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_graph import PostgresAssetStore  # noqa: E402
from audit import PostgresAuditSink  # noqa: E402
from recon.active.executor import CommandResult, SubprocessExecutor  # noqa: E402
from recon.active.nmap import NmapTool  # noqa: E402
from recon.active.ratelimit import RateLimiter  # noqa: E402
from recon.active.runner import GatedActiveRunner  # noqa: E402
from scope_engine import (  # noqa: E402
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
)


class RecordingSubprocessExecutor(SubprocessExecutor):
    """Real subprocess execution that ALSO records every argv/stdin, so we can
    prove a denied target was never handed to any tool by any channel."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Optional[str]]] = []

    async def run(self, argv, *, timeout=None, stdin=None) -> CommandResult:
        self.calls.append((list(argv), stdin))
        return await super().run(argv, timeout=timeout, stdin=stdin)

    def contacted(self, token: str) -> bool:
        for argv, stdin in self.calls:
            if any(token in a for a in argv):
                return True
            if stdin and token in stdin:
                return True
        return False


async def main() -> int:
    dsn = os.environ["RECON_DATABASE_URL"]
    org = os.environ["RECON_SELF_ORG_ID"]
    eng = os.environ["RECON_SELF_ENGAGEMENT_ID"]
    self_target = os.environ.get("RECON_SELF_TARGET", "127.0.0.1")
    deny_target = os.environ.get("RECON_DENY_TARGET", "192.0.2.1")

    # The authorized surface for THIS engagement: only the box's own loopback.
    scope = ScopeRecord(
        engagement_id=eng,
        source_kind=AuthSourceKind.CLIENT_LETTER,
        targets=[ScopeTarget(Disposition.INCLUDE, MatchKind.CIDR, f"{self_target}/32")],
        allowed_test_types=frozenset({"recon_active"}),
    )

    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        # Least-privilege + RLS: drop to recon_app and pin the tenant GUCs the
        # migration-002 policies read (set server-side, never from client input).
        await conn.execute("SET ROLE recon_app")
        await conn.execute("SELECT set_config('app.current_org', $1, false)", org)
        await conn.execute("SELECT set_config('app.current_role', 'operator', false)")
        await conn.execute("SELECT set_config('app.current_engagement', $1, false)", eng)

        executor = RecordingSubprocessExecutor()
        runner = GatedActiveRunner(
            scope=scope,
            store=PostgresAssetStore(conn),
            audit=PostgresAuditSink(conn),
            executor=executor,
            rate_limiter=RateLimiter(60),
            actor="active-plane:self-test",
        )
        print(f"scope: INCLUDE {self_target}/32 | test_type=recon_active | rate=60/min")
        print(f"targets: {self_target} (authorized)  +  {deny_target} (out-of-scope)\n")

        res = await runner.run(
            NmapTool(top_ports=100),
            [self_target, deny_target],
            organization_id=org,
            engagement_id=eng,
        )
        print(
            f"RESULT: ran={res.ran} returncode={res.returncode} "
            f"allowed={res.allowed} denied={[d[0] for d in res.denied]} "
            f"observations={res.observations}\n"
        )

        # ---- hard proof the gate held -------------------------------------------
        ok = True
        if self_target not in res.allowed:
            print(f"FAIL: {self_target} should have been allowed"); ok = False
        if deny_target not in [d[0] for d in res.denied]:
            print(f"FAIL: {deny_target} should have been denied"); ok = False
        if executor.contacted(deny_target):
            print(f"FAIL: denied {deny_target} was handed to a tool!"); ok = False
        if not executor.contacted(self_target):
            print(f"WARN: authorized {self_target} never appeared in an argv")
        print(
            f"GATE PROOF: denied-never-contacted={not executor.contacted(deny_target)}  "
            f"authorized-contacted={executor.contacted(self_target)}\n"
        )

        # ---- what landed in the asset graph + audit -----------------------------
        assets = await conn.fetch(
            "SELECT kind, canonical_key, confidence, attributes FROM assets "
            "WHERE organization_id=$1 ORDER BY canonical_key",
            org,
        )
        print("assets now in the graph (this engagement):")
        for a in assets:
            print(f"  [{a['kind']}] {a['canonical_key']}  conf={a['confidence']}  {a['attributes']}")

        audit = await conn.fetch(
            "SELECT action, decision, target, reason FROM audit_log "
            "WHERE engagement_id=$1 ORDER BY at DESC LIMIT 12",
            eng,
        )
        print("\nimmutable audit trail:")
        for r in audit:
            print(
                f"  {r['action']:<24} {r['decision'] or '-':<5} "
                f"{r['target'] or '':<16} {r['reason'] or ''}"
            )

        return 0 if ok else 1
    finally:
        await conn.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
