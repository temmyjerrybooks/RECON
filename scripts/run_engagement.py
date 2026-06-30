"""Neutral, autonomous engagement runner — the active plane's one-command workhorse.

Given an engagement (org+engagement rows already exist) and a NEUTRAL scope spec
(inclusions/exclusions + RoE level + allowed test types — source-agnostic, works for
your own assets, a client letter, or a bounty program), this runs the FULL gated
pipeline autonomously, with NO per-action approval:

    gate (per target) -> active recon (nmap) -> [exploitation (nuclei) if RoE permits]

The ONE hard line stays: every target passes authorize_active_test() before any tool
sees it (exclusions win; out-of-scope/window/type ⇒ denied + audited, never contacted).
Within scope it runs at full power. Writes assets + findings to the graph and an
immutable audit row for every decision, through the RLS-enforced recon_app role.

Env:
  RECON_DATABASE_URL        recon_active login DSN (least-priv, NOBYPASSRLS)
  RECON_ORG_ID              organization uuid
  RECON_ENGAGEMENT_ID       engagement uuid
  RECON_SCOPE_INCLUDES      comma list (e.g. "51.15.184.22/32,*.example.com")
  RECON_SCOPE_EXCLUDES      comma list (optional)
  RECON_ROE_LEVEL           0..4 (default 2)
  RECON_TEST_TYPES          comma (default "recon_active,web_owasp")
  RECON_TARGETS             comma list of concrete hosts/IPs to actively probe
                            (optional; defaults to the concrete inclusions)
  RECON_RUN_EXPLOIT         "1" to run the nuclei exploitation stage (default "0")
  RECON_NMAP_TOP_PORTS      default 200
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


def _csv(name: str, default: str = "") -> list[str]:
    return [s.strip() for s in os.environ.get(name, default).split(",") if s.strip()]


def _match_kind(pattern: str) -> MatchKind:
    """Infer the match kind from the pattern shape — neutral across scope sources."""
    if "/" in pattern:
        return MatchKind.CIDR
    if pattern.startswith("*.") or any(c.isalpha() for c in pattern):
        return MatchKind.DOMAIN_SUFFIX
    return MatchKind.CIDR  # bare IP -> treat as a /32 below


def _to_target(disp: Disposition, pattern: str) -> ScopeTarget:
    kind = _match_kind(pattern)
    if kind is MatchKind.CIDR and "/" not in pattern:
        pattern = f"{pattern}/32"  # bare IP -> exact host
    return ScopeTarget(disp, kind, pattern)


class _RecordingExecutor(SubprocessExecutor):
    """Real execution + a record of every argv/stdin (proves denied never contacted)."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Optional[str]]] = []

    async def run(self, argv, *, timeout=None, stdin=None) -> CommandResult:
        self.calls.append((list(argv), stdin))
        return await super().run(argv, timeout=timeout, stdin=stdin)

    def contacted(self, token: str) -> bool:
        return any(
            any(token in a for a in argv) or (stdin and token in stdin)
            for argv, stdin in self.calls
        )


async def main() -> int:
    dsn = os.environ["RECON_DATABASE_URL"]
    org = os.environ["RECON_ORG_ID"]
    eng = os.environ["RECON_ENGAGEMENT_ID"]
    includes = _csv("RECON_SCOPE_INCLUDES")
    excludes = _csv("RECON_SCOPE_EXCLUDES")
    level = int(os.environ.get("RECON_ROE_LEVEL", "2"))
    test_types = frozenset(_csv("RECON_TEST_TYPES", "recon_active,web_owasp"))
    run_exploit = os.environ.get("RECON_RUN_EXPLOIT", "0") == "1"
    top_ports = int(os.environ.get("RECON_NMAP_TOP_PORTS", "200"))
    if not includes:
        raise SystemExit("RECON_SCOPE_INCLUDES is required (neutral scope inclusions)")

    # Concrete hosts/IPs to actively probe: explicit list, else the concrete inclusions
    # (a wildcard like *.example.com can't be probed directly — needs subdomain recon).
    targets = _csv("RECON_TARGETS") or [
        i.rstrip("/32").split("/")[0] for i in includes if not i.startswith("*.")
    ]

    scope = ScopeRecord(
        engagement_id=eng,
        source_kind=AuthSourceKind.CLIENT_LETTER,  # neutral: same gate for any source
        targets=[_to_target(Disposition.INCLUDE, p) for p in includes]
        + [_to_target(Disposition.EXCLUDE, p) for p in excludes],
        allowed_test_types=test_types,
    )

    import asyncpg

    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute("SET ROLE recon_app")
        await conn.execute("SELECT set_config('app.current_org', $1, false)", org)
        await conn.execute("SELECT set_config('app.current_role', 'operator', false)")
        await conn.execute("SELECT set_config('app.current_engagement', $1, false)", eng)

        executor = _RecordingExecutor()
        store = PostgresAssetStore(conn)
        audit = PostgresAuditSink(conn)
        limiter = RateLimiter(max(1, 60))

        print(f"== engagement {eng}")
        print(f"   scope includes={includes} excludes={excludes or '[]'}")
        print(f"   RoE level={level} test_types={sorted(test_types)} targets={targets}")
        print(f"   exploitation stage: {'ON' if run_exploit else 'off (RoE-gated)'}\n")

        # ---- Stage 1: gated active recon (nmap service detection) ---------------
        runner = GatedActiveRunner(
            scope=scope, store=store, audit=audit, executor=executor,
            rate_limiter=limiter, actor="active-plane:engagement",
        )
        rec = await runner.run(
            NmapTool(top_ports=top_ports), targets,
            organization_id=org, engagement_id=eng,
        )
        print(f"[recon] ran={rec.ran} rc={rec.returncode} allowed={rec.allowed} "
              f"denied={[d[0] for d in rec.denied]} observations={rec.observations}")
        for t, reason in rec.denied:
            print(f"        DENY {t}: {reason}")

        # ---- Stage 2: gated exploitation (nuclei) — only when RoE permits -------
        findings = 0
        if run_exploit and rec.allowed:
            from testing import (  # local import: only needed for the exploit stage
                ExploitOrchestrator, PostgresFindingStore, RulesOfEngagement, TestTarget,
            )
            from testing.modules import nuclei_exploits

            roe = RulesOfEngagement.from_level(level, test_types)
            print(f"\n[exploit] RoE max_intensity={roe.max_intensity.name} "
                  f"caps={sorted(c.value for c in roe.capabilities)}")
            orch = ExploitOrchestrator(
                scope=scope, roe=roe, audit=audit, executor=executor,
                finding_store=PostgresFindingStore(conn),
            )
            tt = [TestTarget(t, kind="service") for t in rec.allowed]
            ex = await orch.run([nuclei_exploits(rate_per_min=120)], tt,
                                organization_id=org, engagement_id=eng)
            findings = ex.findings
            print(f"[exploit] considered={ex.considered} allowed={ex.allowed} "
                  f"denied={ex.denied} findings={ex.findings}")

        # ---- safety assertion: nothing out-of-scope was ever contacted ----------
        for t, _ in rec.denied:
            if executor.contacted(t):
                print(f"FAIL: denied target {t} was handed to a tool!")
                return 1

        # ---- report -------------------------------------------------------------
        assets = await conn.fetch(
            "SELECT kind, canonical_key, attributes FROM assets WHERE organization_id=$1 "
            "ORDER BY last_seen DESC LIMIT 25", org)
        print(f"\nassets in graph ({len(assets)} shown):")
        for a in assets:
            print(f"  [{a['kind']}] {a['canonical_key']}  {a['attributes']}")
        audit_rows = await conn.fetch(
            "SELECT action, decision, target FROM audit_log WHERE engagement_id=$1 "
            "ORDER BY at DESC LIMIT 10", eng)
        print("\nrecent audit:")
        for r in audit_rows:
            print(f"  {r['action']:<24} {r['decision'] or '-':<5} {r['target'] or ''}")
        print(f"\nDONE: recon_observations={rec.observations} findings={findings}")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
