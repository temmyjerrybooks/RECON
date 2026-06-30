"""Orchestrator acceptance (Phase 6):

  * in-scope + RoE-permitted exploitation => VALIDATED finding with redacted
    evidence and a full audit trail (allow + run + finding);
  * out-of-scope / RoE-disallowed (e.g. destructive without opt-in) => refused,
    audited DENY, tool never run, NO finding;
  * an unconfirmed candidate (a lead) NEVER becomes a finding (THE WALL);
  * rate-limit tokens spent only on authorized actions;
  * re-running is idempotent (no duplicate findings).
"""
from recon.active.executor import FixtureExecutor
from testing import (
    CandidateFinding,
    Capability,
    ExploitOrchestrator,
    ModuleSpec,
    Severity,
    TestIntensity,
    TestTarget,
)

from .conftest import ENG, NOW, ORG, FixtureModule, make_roe, make_scope

# A confirmed exploit candidate whose evidence carries a secret (to test redaction).
_CONFIRMED = CandidateFinding(
    title="SQL injection — authn bypass",
    severity=Severity.CRITICAL,
    asset="",  # re-homed onto the target by FixtureModule
    confirmed=True,
    evidence={
        "request": "GET /login HTTP/1.1\nAuthorization: Bearer SUPERSECRET\nX-API-Key: abc123",
        "matched_at": "https://api.acme.com/login",
    },
    signature="sqli-login",
)
_LEAD = CandidateFinding(
    title="Maybe-vulnerable banner", severity=Severity.MEDIUM, asset="", confirmed=False,
    signature="banner-lead",
)

EXPLOIT_SPEC = ModuleSpec(
    name="exploit", source="nuclei", test_type="web_owasp",
    intensity=TestIntensity.INTRUSIVE, capabilities=frozenset({Capability.EXPLOITATION}),
)
DESTRUCTIVE_SPEC = ModuleSpec(
    name="dos", source="x", test_type="web_owasp", intensity=TestIntensity.DESTRUCTIVE,
)


def _orch(scope, roe, audit, findings, executor, limiter=None):
    return ExploitOrchestrator(
        scope=scope, roe=roe, audit=audit, executor=executor,
        finding_store=findings, rate_limiter=limiter,
    )


async def test_validated_exploitation_produces_finding_with_evidence_and_audit(audit, findings):
    mod = FixtureModule(EXPLOIT_SPEC, [_CONFIRMED])
    ex = FixtureExecutor()  # rc=0; module dictates candidates
    res = await _orch(make_scope(), make_roe(3), audit, findings, ex).run(
        [mod], [TestTarget("api.acme.com", kind="endpoint")],
        organization_id=ORG, engagement_id=ENG, now=NOW,
    )

    assert res.allowed == 1 and res.findings == 1
    row = findings.all()[0]
    assert row["severity"] == "Critical" and row["validated"] is True
    assert row["asset"] == "api.acme.com" and row["status"] == "validated"
    # evidence stored but secrets redacted (§1.C).
    req = row["evidence"]["request"]
    assert "SUPERSECRET" not in req and "[REDACTED]" in req
    assert row["evidence"]["matched_at"] == "https://api.acme.com/login"
    # full audit trail: allow + run + finding.
    actions = [e["action"] for e in audit.entries]
    assert "test.exploit.gate" in actions
    assert any(a.endswith(".run") for a in actions)
    assert any(a.endswith(".finding") for a in actions)
    assert audit.targets_with_decision("allow") == {"api.acme.com"}


async def test_destructive_without_optin_is_refused_and_not_run(audit, findings):
    mod = FixtureModule(DESTRUCTIVE_SPEC, [_CONFIRMED])
    ex = FixtureExecutor()
    # level 3 RoE: destructive NOT opted in.
    res = await _orch(make_scope(), make_roe(3), audit, findings, ex).run(
        [mod], [TestTarget("api.acme.com")], organization_id=ORG, engagement_id=ENG, now=NOW,
    )
    assert res.allowed == 0 and res.findings == 0
    assert ex.calls == []  # the destructive tool was NEVER executed
    assert audit.targets_with_decision("deny") == {"api.acme.com"}
    assert findings.all() == []


async def test_out_of_scope_target_refused(audit, findings):
    mod = FixtureModule(EXPLOIT_SPEC, [_CONFIRMED])
    ex = FixtureExecutor()
    res = await _orch(make_scope(), make_roe(3), audit, findings, ex).run(
        [mod], [TestTarget("evil.com")], organization_id=ORG, engagement_id=ENG, now=NOW,
    )
    assert res.allowed == 0 and not ex.contacted("evil.com")
    assert audit.targets_with_decision("deny") == {"evil.com"}


async def test_no_roe_denies_all_actions(audit, findings):
    mod = FixtureModule(EXPLOIT_SPEC, [_CONFIRMED])
    ex = FixtureExecutor()
    res = await _orch(make_scope(), None, audit, findings, ex).run(  # RoE missing
        [mod], [TestTarget("api.acme.com")], organization_id=ORG, engagement_id=ENG, now=NOW,
    )
    assert res.allowed == 0 and res.findings == 0 and ex.calls == []


async def test_unconfirmed_candidate_does_not_become_a_finding(audit, findings):
    mod = FixtureModule(EXPLOIT_SPEC, [_LEAD])  # confirmed=False
    ex = FixtureExecutor()
    res = await _orch(make_scope(), make_roe(3), audit, findings, ex).run(
        [mod], [TestTarget("api.acme.com")], organization_id=ORG, engagement_id=ENG, now=NOW,
    )
    assert res.allowed == 1  # it ran (gated through)...
    assert res.findings == 0 and findings.all() == []  # ...but a lead is not a finding


async def test_rerun_is_idempotent(audit, findings):
    mod = FixtureModule(EXPLOIT_SPEC, [_CONFIRMED])
    runner = _orch(make_scope(), make_roe(3), audit, findings, FixtureExecutor())
    tgt = [TestTarget("api.acme.com")]
    await runner.run([mod], tgt, organization_id=ORG, engagement_id=ENG, now=NOW)
    await runner.run([mod], tgt, organization_id=ORG, engagement_id=ENG, now=NOW)
    assert len(findings.all()) == 1  # same finding upserted in place, not duplicated


async def test_rate_limiter_spent_only_on_allowed(audit, findings, limiter):
    mod = FixtureModule(EXPLOIT_SPEC, [_CONFIRMED])
    ex = FixtureExecutor()
    await _orch(make_scope(), make_roe(3), audit, findings, ex, limiter).run(
        [mod],
        [TestTarget("api.acme.com"), TestTarget("vpn.acme.com"), TestTarget("evil.com")],
        organization_id=ORG, engagement_id=ENG, now=NOW,
    )
    assert limiter.acquired == 2  # evil.com denied -> no token
