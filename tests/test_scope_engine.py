"""Scope engine tests — the gate's safety properties, stated as assertions.

Run: pytest -q  (from the recon_platform directory)
"""
from datetime import datetime, timezone

import pytest

from scope_engine import (
    AuthSourceKind,
    BountyPolicyAdapter,
    ClientLetterAdapter,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
    TimeWindow,
    authorize_active_test,
    is_in_scope,
)
from scope_engine.matching import hostname_of, matches

UTC = timezone.utc


# ----------------------------- matching --------------------------------------

def test_exact_is_case_insensitive():
    assert matches("API.acme.com", MatchKind.EXACT, "api.acme.com")
    assert not matches("api.acme.com", MatchKind.EXACT, "x.api.acme.com")


def test_domain_suffix_matches_self_and_subdomains():
    assert matches("acme.com", MatchKind.DOMAIN_SUFFIX, "acme.com")
    assert matches("acme.com", MatchKind.DOMAIN_SUFFIX, "api.acme.com")
    assert matches("*.acme.com", MatchKind.DOMAIN_SUFFIX, "deep.api.acme.com")
    # must NOT match a look-alike sibling domain
    assert not matches("acme.com", MatchKind.DOMAIN_SUFFIX, "notacme.com")
    assert not matches("acme.com", MatchKind.DOMAIN_SUFFIX, "acme.com.evil.net")


def test_domain_suffix_extracts_host_from_url():
    assert matches("acme.com", MatchKind.DOMAIN_SUFFIX, "https://api.acme.com/login?x=1")
    assert matches("acme.com", MatchKind.DOMAIN_SUFFIX, "api.acme.com:8443")


def test_cidr_and_ip():
    assert matches("203.0.113.0/24", MatchKind.CIDR, "203.0.113.55")
    assert not matches("203.0.113.0/24", MatchKind.CIDR, "203.0.114.1")
    assert matches("203.0.113.5", MatchKind.IP_ADDRESS, "203.0.113.5")


def test_url_glob():
    assert matches("https://acme.com/api/*", MatchKind.URL_GLOB, "https://acme.com/api/users")
    assert not matches("https://acme.com/api/*", MatchKind.URL_GLOB, "https://acme.com/admin")


def test_malformed_patterns_fail_closed():
    # bad CIDR, bad regex, garbage IP -> never an accidental allow
    assert matches("not-a-cidr", MatchKind.CIDR, "203.0.113.5") is False
    assert matches("(((", MatchKind.REGEX, "anything") is False
    assert matches("999.999.999.999", MatchKind.IP_ADDRESS, "203.0.113.5") is False


def test_hostname_of_helper():
    assert hostname_of("HTTPS://API.Acme.com:443/path") == "api.acme.com"
    assert hostname_of("api.acme.com.") == "api.acme.com"


# --------------------------- enforcement -------------------------------------

def _scope(**kw) -> ScopeRecord:
    base = dict(
        engagement_id="eng-1",
        source_kind=AuthSourceKind.MANUAL_GRANT,
        targets=[
            ScopeTarget(Disposition.INCLUDE, MatchKind.DOMAIN_SUFFIX, "acme.com"),
            ScopeTarget(Disposition.EXCLUDE, MatchKind.DOMAIN_SUFFIX, "payments.acme.com"),
        ],
        allowed_test_types=frozenset({"web_owasp"}),
    )
    base.update(kw)
    return ScopeRecord(**base)


def test_in_scope_target_allowed():
    assert is_in_scope(_scope(), "api.acme.com").allowed


def test_out_of_scope_target_denied():
    d = is_in_scope(_scope(), "google.com")
    assert not d.allowed and "not within any authorized inclusion" in d.reason


def test_exclusion_beats_inclusion():
    # payments.acme.com is inside *.acme.com but explicitly excluded -> deny
    d = is_in_scope(_scope(), "payments.acme.com")
    assert not d.allowed and "exclusion" in d.reason


def test_inactive_scope_denied():
    assert not is_in_scope(_scope(is_active=False), "api.acme.com").allowed


def test_outside_testing_window_denied():
    win = TimeWindow(datetime(2026, 7, 1, tzinfo=UTC), datetime(2026, 7, 14, tzinfo=UTC))
    s = _scope(testing_window=win)
    inside = datetime(2026, 7, 5, tzinfo=UTC)
    outside = datetime(2026, 8, 1, tzinfo=UTC)
    assert is_in_scope(s, "api.acme.com", now=inside).allowed
    assert not is_in_scope(s, "api.acme.com", now=outside).allowed


def test_empty_target_denied():
    assert not is_in_scope(_scope(), "   ").allowed


def test_active_test_requires_permitted_type():
    s = _scope()
    assert authorize_active_test(s, "api.acme.com", "web_owasp").allowed
    denied = authorize_active_test(s, "api.acme.com", "exploit_rce")
    assert not denied.allowed and "not permitted" in denied.reason


# ----------------------------- adapters --------------------------------------

def test_client_letter_adapter_roundtrip_and_enforcement():
    form = {
        "engagement_id": "eng-2026-014",
        "in_scope": ["*.acme.com", "203.0.113.0/24"],
        "out_of_scope": ["payments.acme.com"],
        "allowed_test_types": ["recon_active", "web_owasp"],
        "window": {"start": "2026-07-01T00:00:00Z", "end": "2026-07-14T23:59:59Z"},
        "provenance": {"raw_document_uri": "s3://letters/acme.pdf"},
    }
    scope = ClientLetterAdapter().parse(form)
    assert scope.source_kind is AuthSourceKind.CLIENT_LETTER
    now = datetime(2026, 7, 5, tzinfo=UTC)
    assert is_in_scope(scope, "api.acme.com", now=now).allowed
    assert is_in_scope(scope, "203.0.113.9", now=now).allowed
    assert not is_in_scope(scope, "payments.acme.com", now=now).allowed   # excluded
    assert not is_in_scope(scope, "evil.com", now=now).allowed            # out of scope


def test_client_letter_requires_in_scope():
    with pytest.raises(ValueError):
        ClientLetterAdapter().parse({"engagement_id": "x", "in_scope": []})


def test_client_letter_classifies_shapes():
    scope = ClientLetterAdapter().parse({
        "engagement_id": "x",
        "in_scope": ["*.acme.com", "10.0.0.0/8", "198.51.100.7", "https://acme.com/api/*", "acme.com"],
    })
    kinds = {t.pattern: t.match_type for t in scope.includes}
    assert kinds["*.acme.com"] is MatchKind.DOMAIN_SUFFIX
    assert kinds["10.0.0.0/8"] is MatchKind.CIDR
    assert kinds["198.51.100.7"] is MatchKind.IP_ADDRESS
    assert kinds["https://acme.com/api/*"] is MatchKind.URL_GLOB
    assert kinds["acme.com"] is MatchKind.DOMAIN_SUFFIX


def test_bounty_policy_adapter_eligible_and_excluded():
    policy = {
        "engagement_id": "h1-acme",
        "scope": [
            {"asset_identifier": "*.acme.com", "asset_type": "WILDCARD", "eligible": True},
            {"asset_identifier": "198.51.100.0/24", "asset_type": "CIDR", "eligible": True},
            {"asset_identifier": "blog.acme.com", "asset_type": "URL", "eligible": False},
        ],
        "permitted_tests": ["recon_active"],
    }
    scope = BountyPolicyAdapter().parse(policy)
    assert scope.source_kind is AuthSourceKind.BOUNTY_POLICY
    assert is_in_scope(scope, "api.acme.com").allowed
    assert is_in_scope(scope, "198.51.100.10").allowed
    # blog is explicitly marked not eligible -> exclusion wins even though it's under *.acme.com
    assert not is_in_scope(scope, "blog.acme.com").allowed


def test_bounty_policy_requires_eligible_asset():
    with pytest.raises(ValueError):
        BountyPolicyAdapter().parse({
            "engagement_id": "x",
            "scope": [{"asset_identifier": "a.com", "asset_type": "URL", "eligible": False}],
        })


def test_both_sources_enforce_identically():
    """Same logical scope from two different sources must gate the same way."""
    letter = ClientLetterAdapter().parse({
        "engagement_id": "a", "in_scope": ["*.acme.com"], "out_of_scope": ["secret.acme.com"],
    })
    bounty = BountyPolicyAdapter().parse({
        "engagement_id": "a",
        "scope": [
            {"asset_identifier": "*.acme.com", "asset_type": "WILDCARD", "eligible": True},
            {"asset_identifier": "secret.acme.com", "asset_type": "URL", "eligible": False},
        ],
    })
    for scope in (letter, bounty):
        assert is_in_scope(scope, "api.acme.com").allowed
        assert not is_in_scope(scope, "secret.acme.com").allowed
        assert not is_in_scope(scope, "other.net").allowed
