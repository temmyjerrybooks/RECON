"""The chassis acceptance (Phase 5): the gate is load-bearing.

  * out-of-scope / out-of-window / disallowed-test-type targets are NEVER contacted
    and produce an audited DENY;
  * an in-scope target is contacted, enriched into the asset graph, and audited ALLOW;
  * exclusions carve a host out of an otherwise-included range;
  * rate-limit tokens are spent only on authorized targets;
  * a failed tool run yields zero observations (fail closed), still audited.
"""
import json

from scope_engine import MatchKind as K

from recon.active import CommandResult, DnsxTool, FixtureExecutor, GatedActiveRunner

from .conftest import NOW, ORG, make_scope


def dns_responder(argv, stdin):
    """Emit a resolved dnsx record for each host handed in on stdin."""
    lines = [
        json.dumps({"host": h, "a": ["203.0.113.5"], "status_code": "NOERROR"})
        for h in (stdin or "").split()
    ]
    return "\n".join(lines) + "\n"


def _runner(scope, store, audit, executor, limiter=None):
    return GatedActiveRunner(
        scope=scope, store=store, audit=audit, executor=executor, rate_limiter=limiter
    )


async def test_out_of_scope_target_never_contacted_and_audited(store, audit):
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")])
    ex = FixtureExecutor(dns_responder)
    res = await _runner(scope, store, audit, ex).run(
        DnsxTool(), ["api.acme.com", "evil.com"], organization_id=ORG, engagement_id="e1", now=NOW
    )

    assert res.allowed == ["api.acme.com"]
    assert [t for t, _ in res.denied] == ["evil.com"]
    # the out-of-scope host was NEVER handed to the tool (argv or stdin)
    assert not ex.contacted("evil.com")
    assert ex.contacted("api.acme.com")
    # audited both ways
    assert audit.targets_with_decision("deny") == {"evil.com"}
    assert audit.targets_with_decision("allow") == {"api.acme.com"}
    # in-scope host enriched into the graph with a resolved IP
    assert res.observations == 1
    api = next(a for a in store._assets.values() if a.canonical_key == "api.acme.com")
    assert api.attributes["resolved_ip"] == "203.0.113.5"


async def test_exclusion_carves_a_host_out(store, audit):
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")], [(K.DOMAIN_SUFFIX, "payments.acme.com")])
    ex = FixtureExecutor(dns_responder)
    res = await _runner(scope, store, audit, ex).run(
        DnsxTool(), ["api.acme.com", "payments.acme.com"], organization_id=ORG, now=NOW
    )
    assert res.allowed == ["api.acme.com"]
    assert not ex.contacted("payments.acme.com")  # exclusion wins, never contacted
    assert audit.targets_with_decision("deny") == {"payments.acme.com"}


async def test_out_of_window_denies_all_and_never_runs(store, audit):
    from datetime import timedelta
    from scope_engine import TimeWindow

    past = TimeWindow(start=NOW - timedelta(days=10), end=NOW - timedelta(days=3))
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")], window=past)
    ex = FixtureExecutor(dns_responder)
    res = await _runner(scope, store, audit, ex).run(
        DnsxTool(), ["api.acme.com", "vpn.acme.com"], organization_id=ORG, now=NOW
    )
    assert res.ran is False and res.allowed == []
    assert ex.calls == []  # the tool was never executed at all
    assert audit.targets_with_decision("deny") == {"api.acme.com", "vpn.acme.com"}
    assert store.asset_count() == 0  # nothing entered the graph


async def test_disallowed_test_type_denies(store, audit):
    # scope permits 'web_owasp' but NOT dnsx's 'recon_active'
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")], test_types=("web_owasp",))
    ex = FixtureExecutor(dns_responder)
    res = await _runner(scope, store, audit, ex).run(
        DnsxTool(), ["api.acme.com"], organization_id=ORG, now=NOW
    )
    assert res.ran is False
    assert not ex.contacted("api.acme.com")


async def test_rate_limiter_spent_only_on_allowed_targets(store, audit, limiter):
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")])
    ex = FixtureExecutor(dns_responder)
    await _runner(scope, store, audit, ex, limiter).run(
        DnsxTool(),
        ["api.acme.com", "vpn.acme.com", "evil.com"],  # 2 allowed, 1 denied
        organization_id=ORG,
        now=NOW,
    )
    assert limiter.acquired == 2  # denied target consumed no token


async def test_failed_tool_run_yields_no_observations(store, audit):
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")])
    ex = FixtureExecutor(lambda argv, stdin: CommandResult(argv, returncode=1, stdout="", stderr="dnsx: error"))
    res = await _runner(scope, store, audit, ex).run(
        DnsxTool(), ["api.acme.com"], organization_id=ORG, now=NOW
    )
    assert res.ran is True and res.observations == 0  # ran, but bad exit -> no obs
    assert store.asset_count() == 0
    # the run is still audited, with the failing return code captured
    run_rows = [e for e in audit.entries if e["action"].endswith(".run")]
    assert run_rows and run_rows[0]["detail"]["returncode"] == 1
