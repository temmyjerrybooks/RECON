"""Active-plane agent — the execution half of the portal "Engage" bridge.

Claims queued engagement_jobs from the control DB and runs the GATED pipeline,
writing observations / findings / audit / job-status back. Per-engagement and
least-privilege: it connects as recon_active, drops to recon_app, and pins the
tenant GUCs, so RLS scopes it to ITS engagement — it can only ever see and update
its own org's jobs (no cross-tenant claim). It never trusts the job blindly: it
rebuilds the ScopeRecord from the job's snapshot and re-gates every target via
authorize_active_test() before any tool runs.

Pause-on-critical: if the exploitation stage yields a high/critical finding, the
job is set to 'paused_approval' and the agent stops; the operator approves in the
portal (status -> 'approved'), and a subsequent claim closes it out.

  RECON_DATABASE_URL        control DB DSN (recon_active, least-priv, NOBYPASSRLS)
  RECON_ORG_ID              org uuid the agent serves
  RECON_ENGAGEMENT_ID       engagement uuid the agent serves
  RECON_AGENT_ID            agent identifier (default: hostname)
  --once                    claim+run one job then exit (default: poll loop)
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import socket
import sys
from typing import Any, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_graph import PostgresAssetStore  # noqa: E402
from audit import PostgresAuditSink  # noqa: E402
from recon.active.dnsx import DnsxTool  # noqa: E402
from recon.active.executor import SubprocessExecutor  # noqa: E402
from recon.active.httpx import HttpxTool  # noqa: E402
from recon.active.naabu import NaabuTool  # noqa: E402
from recon.active.nmap import NmapTool  # noqa: E402
from recon.active.ratelimit import RateLimiter  # noqa: E402
from recon.active.runner import GatedActiveRunner  # noqa: E402
from recon.active.subfinder import SubfinderTool  # noqa: E402
from scope_engine import (  # noqa: E402
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
)
from scope_engine.matching import hostname_of  # noqa: E402

_CONCRETE = {"cidr", "ip_address", "exact"}  # match kinds we can probe directly


def _row_get(row: Any, key: str, default: Any = None) -> Any:
    """Read from asyncpg.Record, dicts, or tiny test doubles without caring which."""
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return getattr(row, key, default)


def _claimed_from_status(job: Any) -> str:
    """The status the agent claimed from, before claim() flips it to running."""
    return str(_row_get(job, "claimed_from_status", _row_get(job, "status", "")))


def _should_pause_for_critical(job: Any, critical_count: int | None) -> bool:
    """Pause once for high/critical findings, but not after operator approval.

    claim() updates queued/approved jobs to running so the current status is always
    "running" inside run_job. The CTE preserves the prior status; an approved job
    has already received the operator go-ahead and must be allowed to finish.
    """
    return bool(critical_count) and _claimed_from_status(job) != "approved"


def _scope_from_snapshot(
    eng: str, snap: dict[str, Any]
) -> tuple[ScopeRecord, list[str], list[str], list[str]]:
    rows = snap.get("targets", [])
    targets = [
        ScopeTarget(Disposition(r["disposition"]), MatchKind(r["match_type"]), r["pattern"])
        for r in rows
    ]
    scope = ScopeRecord(
        engagement_id=eng,
        source_kind=AuthSourceKind.CLIENT_LETTER,
        targets=targets,
        allowed_test_types=frozenset({"recon_active", "web_owasp"}),
    )
    domain_seeds: list[str] = []
    probe_targets: list[str] = []
    web_targets: list[str] = []
    for r in rows:
        if r["disposition"] != "include":
            continue
        match_type = str(r["match_type"])
        pattern = str(r["pattern"]).strip()
        if not pattern:
            continue
        if match_type == "domain_suffix":
            domain = _domain_seed(pattern)
            if domain:
                domain_seeds.append(domain)
                web_targets.append(domain)
            continue
        if match_type in _CONCRETE:
            probe = _probe_target(pattern, match_type)
            if probe:
                probe_targets.append(probe)
            web = _web_target(pattern, match_type)
            if web:
                web_targets.append(web)
            seed = _domain_seed(pattern)
            if seed:
                domain_seeds.append(seed)
    return scope, _unique(domain_seeds), _unique(probe_targets), _unique(web_targets)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def _domain_seed(pattern: str) -> str:
    host = hostname_of(pattern.lstrip("*."))
    if not host or _is_ip_or_cidr(host):
        return ""
    return host


def _probe_target(pattern: str, match_type: str) -> str:
    if match_type == "cidr":
        return pattern
    if match_type == "ip_address":
        return pattern.split("/", 1)[0]
    host = hostname_of(pattern)
    return host or pattern.split("/", 1)[0]


def _web_target(pattern: str, match_type: str) -> str:
    if match_type == "cidr":
        return ""
    if pattern.startswith(("http://", "https://")):
        return pattern
    host = hostname_of(pattern)
    return host or pattern


def _is_ip_or_cidr(value: str) -> bool:
    try:
        if "/" in value:
            ipaddress.ip_network(value, strict=False)
        else:
            ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


async def _enter_tenant(conn: Any, org: str, eng: str) -> None:
    await conn.execute("SET ROLE recon_app")
    await conn.execute("SELECT set_config('app.current_org', $1, false)", org)
    await conn.execute("SELECT set_config('app.current_role', 'operator', false)")
    await conn.execute("SELECT set_config('app.current_engagement', $1, false)", eng)


async def claim(conn: Any, eng: str, agent_id: str) -> Optional[Any]:
    """Atomically take one runnable job for this engagement (RLS already scopes org)."""
    return await conn.fetchrow(
        """
        WITH next_job AS (
            SELECT id, status AS claimed_from_status
            FROM engagement_jobs
            WHERE engagement_id=$1 AND status IN ('queued','approved')
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED LIMIT 1
        )
        UPDATE engagement_jobs j
           SET status='running', agent_id=$2,
               started_at=COALESCE(started_at, now()), updated_at=now()
          FROM next_job
         WHERE j.id = next_job.id
        RETURNING j.*, next_job.claimed_from_status
        """,
        eng,
        agent_id,
    )


async def run_job(conn: Any, job: Any, agent_id: str) -> None:
    org, eng = str(job["organization_id"]), str(job["engagement_id"])
    snap = job["scope_snapshot"]
    if isinstance(snap, str):
        snap = json.loads(snap or "{}")
    scope, domain_seeds, probe_targets, web_targets = _scope_from_snapshot(eng, snap)

    executor = SubprocessExecutor()
    runner = GatedActiveRunner(
        scope=scope,
        store=PostgresAssetStore(conn),
        audit=PostgresAuditSink(conn),
        executor=executor,
        rate_limiter=RateLimiter(60),
        actor=f"agent:{agent_id}",
    )
    stats = {
        "allowed": [],
        "denied": [],
        "observations": 0,
        "findings": 0,
        "pipeline": [],
    }
    kind = str(job["kind"])
    do_recon = kind in {"recon", "full"} or not job["run_exploit"]
    do_validate = kind in {"validate", "full"}
    do_exploit = bool(job["run_exploit"]) or kind in {"exploit", "full"}

    async def run_stage(name: str, tool: Any, targets: list[str]) -> list[str]:
        if not targets:
            stats["pipeline"].append({"stage": name, "status": "skipped", "reason": "no targets"})
            return []
        rec = await runner.run(tool, targets, organization_id=org, engagement_id=eng)
        stage = {
            "stage": name,
            "tool": rec.tool,
            "requested": rec.requested,
            "allowed": len(rec.allowed),
            "denied": len(rec.denied),
            "observations": rec.observations,
            "ran": rec.ran,
            "returncode": rec.returncode,
        }
        stats["pipeline"].append(stage)
        stats["allowed"] = _unique(list(stats["allowed"]) + rec.allowed)
        stats["denied"] = _unique(list(stats["denied"]) + [d[0] for d in rec.denied])
        stats["observations"] = int(stats["observations"]) + rec.observations
        await conn.execute(
            "UPDATE engagement_jobs SET stats=$2::jsonb, updated_at=now() WHERE id=$1",
            job["id"], json.dumps(stats),
        )
        return rec.allowed

    recon_allowed: list[str] = []
    if do_recon:
        recon_allowed += await run_stage("subdomains", SubfinderTool(), domain_seeds)
        recon_allowed += await run_stage("dns", DnsxTool(), _unique(domain_seeds + web_targets))
        recon_allowed += await run_stage("ports", NaabuTool(top_ports="100"), probe_targets)
        recon_allowed += await run_stage("http", HttpxTool(rate_per_min=120), web_targets)
        recon_allowed += await run_stage("services", NmapTool(top_ports=100), probe_targets)

    paused = False
    test_targets = _unique(web_targets + recon_allowed + probe_targets)
    if (do_validate or do_exploit) and test_targets:
        from testing import (  # imported only for the exploit stage
            ExploitOrchestrator, PostgresFindingStore, RulesOfEngagement, TestTarget,
        )
        from testing.modules import nuclei_exploits, nuclei_exposures, sqlmap_sqli

        roe = RulesOfEngagement.from_level(job["roe_level"], frozenset({"recon_active", "web_owasp"}))
        orch = ExploitOrchestrator(
            scope=scope, roe=roe, audit=PostgresAuditSink(conn),
            executor=executor, finding_store=PostgresFindingStore(conn),
        )
        modules = []
        if do_validate:
            modules.append(nuclei_exposures(rate_per_min=120))
        if do_exploit:
            modules.append(nuclei_exploits(rate_per_min=120))
            modules.append(sqlmap_sqli(output_dir="/tmp/recon-sqlmap"))
        ex = await orch.run(
            modules,
            [
                TestTarget(
                    t,
                    kind="endpoint" if t.startswith(("http://", "https://")) else "service",
                )
                for t in test_targets
            ],
            organization_id=org, engagement_id=eng,
        )
        stats["findings"] = ex.findings
        stats["pipeline"].append(
            {
                "stage": "validation_exploitation",
                "modules": list(ex.by_module.keys()),
                "considered": ex.considered,
                "allowed": ex.allowed,
                "denied": ex.denied,
                "findings": ex.findings,
            }
        )
        # pause-on-critical: a high/critical finding stops for operator approval.
        crit = await conn.fetchval(
            "SELECT count(*) FROM findings WHERE engagement_id=$1 AND severity IN ('High','Critical') "
            "AND found_at >= $2",
            eng, job["started_at"],
        )
        if _should_pause_for_critical(job, crit):
            paused = True
            await conn.execute(
                "UPDATE engagement_jobs SET status='paused_approval', stats=$2::jsonb, "
                "paused_reason=$3, updated_at=now() WHERE id=$1",
                job["id"], json.dumps(stats),
                f"{crit} high/critical finding(s) — operator approval required before continuing",
            )

    if not paused:
        await conn.execute(
            "UPDATE engagement_jobs SET status='done', stats=$2::jsonb, finished_at=now(), "
            "updated_at=now() WHERE id=$1",
            job["id"], json.dumps(stats),
        )
    return stats, paused  # type: ignore[return-value]


async def main() -> int:
    once = "--once" in sys.argv
    dsn = os.environ["RECON_DATABASE_URL"]
    org = os.environ["RECON_ORG_ID"]
    eng = os.environ["RECON_ENGAGEMENT_ID"]
    agent_id = os.environ.get("RECON_AGENT_ID", socket.gethostname())

    import asyncpg

    while True:
        conn = await asyncpg.connect(dsn)
        try:
            await _enter_tenant(conn, org, eng)
            job = await claim(conn, eng, agent_id)
            if job is None:
                if once:
                    print("no runnable job")
                    return 0
            else:
                print(f"claimed job {job['id']} kind={job['kind']} run_exploit={job['run_exploit']}")
                try:
                    stats, paused = await run_job(conn, job, agent_id)
                    print(f"  -> {'PAUSED for approval' if paused else 'done'}  stats={stats}")
                except Exception as exc:  # fail closed: mark the job failed, never silent
                    await conn.execute("RESET ROLE")
                    await _enter_tenant(conn, org, eng)
                    await conn.execute(
                        "UPDATE engagement_jobs SET status='failed', error=$2, finished_at=now(), "
                        "updated_at=now() WHERE id=$1",
                        job["id"], str(exc)[:500],
                    )
                    print(f"  -> FAILED: {exc}")
                if once:
                    return 0
        finally:
            await conn.close()
        await asyncio.sleep(5)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
