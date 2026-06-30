"""Signal scoring: determinism (the load-bearing property), the factor weights,
and REAPPEARED as its own high-signal class."""
from asset_graph import AssetKind
from intel.models import SignalClass
from intel.signals import score_asset, score_change

from .conftest import NOW, av, cv


def test_scorer_is_deterministic_same_inputs_same_score_and_reason():
    a = av("vpn.acme.com", age_days=0.5)
    s1 = score_asset(a, now=NOW)
    s2 = score_asset(a, now=NOW)
    assert s1 is not None and s2 is not None
    # Same inputs -> identical score AND identical reason string (no queue churn).
    assert s1 == s2
    assert s1.score == s2.score
    assert s1.rationale == s2.rationale
    assert s1.headline == s2.headline


def test_fresh_sensitive_host_outranks_stale_plain_host():
    fresh_vpn = score_asset(av("vpn.acme.com", age_days=0.5), now=NOW)
    stale_plain = score_asset(av("static.acme.com", age_days=400), now=NOW)
    assert fresh_vpn is not None
    assert stale_plain is None  # nothing interesting -> no signal at all
    assert fresh_vpn.score >= 50
    assert fresh_vpn.severity_class in (SignalClass.HIGH, SignalClass.CRIT)


def test_sensitive_keyword_matches_token_not_substring():
    # 'dev' must match dev.acme.com but NOT developers.acme.com
    assert score_asset(av("dev.acme.com", age_days=400), now=NOW) is not None
    assert score_asset(av("developers.acme.com", age_days=400), now=NOW) is None


def test_exposed_login_endpoint_scores():
    # '/login' triggers the login factor without also tripping a sensitive keyword.
    s = score_asset(
        av("shop.acme.com/login", kind=AssetKind.ENDPOINT, age_days=400), now=NOW
    )
    assert s is not None
    assert s.kind == "exposed_login"
    assert any(f["id"] == "exposed_login" for f in s.evidence["factors"])


def test_admin_endpoint_combines_keyword_and_login_factors():
    # /admin trips BOTH the sensitive-keyword and exposed-login factors; both are
    # recorded in evidence and the score reflects their sum.
    s = score_asset(av("app.acme.com/admin", kind=AssetKind.ENDPOINT, age_days=400), now=NOW)
    assert s is not None
    ids = {f["id"] for f in s.evidence["factors"]}
    assert {"sensitive_hostname", "exposed_login"} <= ids


def test_non_live_asset_produces_no_signal():
    assert score_asset(av("old.acme.com", age_days=2, is_live=False), now=NOW) is None


def test_reappeared_is_high_signal_and_separate_from_new():
    reappear = score_change(cv("vpn.acme.com", detail={"reappeared": True}), now=NOW)
    assert reappear is not None
    assert reappear.kind == "reappeared"
    assert reappear.score >= 50
    assert reappear.severity_class in (SignalClass.HIGH, SignalClass.CRIT)
    # a plain NEW change is NOT scored by score_change (handled via score_asset)
    assert score_change(cv("x.acme.com", change_type="new"), now=NOW) is None
    # a non-reappear 'changed' is also not a reappear signal
    assert score_change(cv("x.acme.com", detail={"changed": {}}), now=NOW) is None


def test_score_is_explainable_rationale_mentions_each_factor():
    s = score_asset(av("vpn.acme.com", age_days=0.5), now=NOW)
    assert s is not None
    assert "24h" in s.rationale  # freshness fragment
    assert "vpn" in s.rationale.lower()  # sensitive keyword fragment
