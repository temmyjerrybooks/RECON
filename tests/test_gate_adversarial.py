"""Adversarial gate tests — the safety pass before Phase 5 crosses the
authorization line. We actively TRY to bypass the scope gate and assert it holds:
look-alike hosts, suffix tricks, userinfo spoofing, unanchored-regex scope
widening, glob path-jumps, malformed patterns, dead windows. Every failure mode
must DENY (fail closed). This is the legal shield — it gets adversarial coverage.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from scope_engine import (
    AuthSourceKind,
    Disposition,
    MatchKind,
    ScopeRecord,
    ScopeTarget,
    TimeWindow,
    authorize_active_test,
    is_in_scope,
)

K = MatchKind
NOW = datetime(2026, 6, 20, 12, 0, 0, tzinfo=timezone.utc)


def scope(
    includes,
    excludes=(),
    *,
    active=True,
    window=None,
    test_types=frozenset({"recon_active"}),
):
    targets = [ScopeTarget(Disposition.INCLUDE, k, p) for k, p in includes]
    targets += [ScopeTarget(Disposition.EXCLUDE, k, p) for k, p in excludes]
    return ScopeRecord(
        engagement_id="e1",
        source_kind=AuthSourceKind.CLIENT_LETTER,
        targets=targets,
        allowed_test_types=test_types,
        testing_window=window,
        is_active=active,
    )


def allowed(s, target) -> bool:
    return is_in_scope(s, target, now=NOW).allowed


# --- domain_suffix: the classic look-alike bypasses must all DENY ---------------

@pytest.mark.parametrize(
    "target",
    [
        "acme.com",
        "www.acme.com",
        "a.b.c.acme.com",
        "ACME.COM",            # case
        "www.acme.com.",       # trailing dot
        "https://api.acme.com/login",  # URL -> host
        "api.acme.com:443",    # host:port
    ],
)
def test_domain_suffix_allows_real_in_scope(target):
    assert allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")]), target)


@pytest.mark.parametrize(
    "target",
    [
        "evilacme.com",            # no dot boundary
        "acme.com.evil.net",       # suffix trick
        "notacme.com",
        "acme-com.net",
        "xacme.com",
        "acme.com.attacker.io",
        "http://api.acme.com@evil.com/",  # userinfo spoof -> real host is evil.com
        "evil.com#api.acme.com",
        "evil.com/api.acme.com",
    ],
)
def test_domain_suffix_denies_lookalikes(target):
    assert not allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")]), target)


# --- exclusions win, unconditionally -------------------------------------------

def test_exclusion_beats_inclusion():
    s = scope([(K.DOMAIN_SUFFIX, "*.acme.com")], [(K.DOMAIN_SUFFIX, "payments.acme.com")])
    assert allowed(s, "api.acme.com")
    assert not allowed(s, "payments.acme.com")
    assert not allowed(s, "x.payments.acme.com")  # exclusion is itself a suffix


# --- regex: INCLUDE is strict (anchored), EXCLUDE stays loose -------------------

def test_regex_include_is_anchored_no_scope_widening():
    s = scope([(K.REGEX, r"acme\.com")])
    assert allowed(s, "acme.com")
    # pre-hardening these matched via re.search and silently widened scope:
    assert not allowed(s, "notacme.com")
    assert not allowed(s, "acme.com.evil.net")


def test_regex_exclude_is_loose_and_denies_more():
    # an unanchored exclusion 'internal' should carve out any host containing it
    s = scope([(K.DOMAIN_SUFFIX, "*.acme.com")], [(K.REGEX, r"internal")])
    assert not allowed(s, "internal.acme.com")
    assert allowed(s, "api.acme.com")


# --- url_glob: a star can't jump a path separator on the include path ----------

def test_url_glob_include_does_not_cross_slash():
    s = scope([(K.URL_GLOB, "https://*.acme.com/*")])
    assert allowed(s, "https://api.acme.com/login")
    assert not allowed(s, "https://evil.com/.acme.com/x")


# --- CIDR / IP: boundaries and version mismatch --------------------------------

def test_cidr_membership_and_boundaries():
    s = scope([(K.CIDR, "203.0.113.0/24")])
    assert allowed(s, "203.0.113.0")
    assert allowed(s, "203.0.113.255")
    assert allowed(s, "203.0.113.42:8443")  # host:port -> ip
    assert not allowed(s, "203.0.114.0")
    assert not allowed(s, "10.0.0.1")
    assert not allowed(s, "2001:db8::1")  # v6 against v4 net -> deny, no crash


# --- fail-closed: every error/edge path DENIES ---------------------------------

def test_inactive_scope_denies_in_scope_target():
    assert not allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")], active=False), "api.acme.com")


def test_outside_window_denies():
    past = TimeWindow(start=NOW - timedelta(days=10), end=NOW - timedelta(days=3))
    assert not allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")], window=past), "api.acme.com")
    future = TimeWindow(start=NOW + timedelta(days=1))
    assert not allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")], window=future), "api.acme.com")


@pytest.mark.parametrize("target", ["", "   ", "\t"])
def test_empty_target_denies(target):
    assert not allowed(scope([(K.DOMAIN_SUFFIX, "*.acme.com")]), target)


def test_malformed_patterns_deny_without_raising():
    assert not allowed(scope([(K.REGEX, "[unterminated(")]), "acme.com")
    assert not allowed(scope([(K.CIDR, "999.0.0.0/8")]), "203.0.113.5")
    assert not allowed(scope([(K.IP_ADDRESS, "not-an-ip")]), "203.0.113.5")


def test_no_inclusions_denies():
    assert not allowed(scope([]), "anything.com")


# --- authorize_active_test: test-type gate on top of scope ---------------------

def test_active_test_requires_permitted_type():
    s = scope([(K.DOMAIN_SUFFIX, "*.acme.com")], test_types=frozenset({"recon_active"}))
    assert authorize_active_test(s, "api.acme.com", "recon_active", now=NOW).allowed
    # in scope but a disallowed test type -> deny
    assert not authorize_active_test(s, "api.acme.com", "exploit", now=NOW).allowed
    # out of scope -> deny regardless of test type
    assert not authorize_active_test(s, "evil.com", "recon_active", now=NOW).allowed


def test_decisions_carry_reason_for_audit():
    d = authorize_active_test(scope([(K.DOMAIN_SUFFIX, "*.acme.com")]), "evil.com", "recon_active", now=NOW)
    assert not d.allowed and d.reason  # non-empty reason string for the audit row
