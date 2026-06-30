"""The RoE gate matrix — the §1.C hard limits as executable assertions."""
from datetime import timedelta

from scope_engine import MatchKind, TimeWindow
from testing import Capability, ModuleSpec, TestIntensity, authorize_test_action

from .conftest import NOW, make_roe, make_scope

SAFE = ModuleSpec(name="safe", source="x", test_type="recon_active", intensity=TestIntensity.SAFE)
INTRUSIVE = ModuleSpec(name="intr", source="x", test_type="web_owasp", intensity=TestIntensity.INTRUSIVE)
DESTRUCTIVE = ModuleSpec(name="dos", source="x", test_type="web_owasp", intensity=TestIntensity.DESTRUCTIVE)
EXPLOIT = ModuleSpec(
    name="exp", source="x", test_type="web_owasp", intensity=TestIntensity.INTRUSIVE,
    capabilities=frozenset({Capability.EXPLOITATION}),
)


def ok(scope, roe, target, spec):
    return authorize_test_action(scope, roe, target, spec, now=NOW).allowed


def test_no_authorization_record_denies_everything():
    # fail closed: no scope OR no RoE => deny.
    assert not ok(None, make_roe(3), "api.acme.com", SAFE)
    assert not ok(make_scope(), None, "api.acme.com", SAFE)


def test_out_of_scope_target_denied():
    assert not ok(make_scope(), make_roe(3), "evil.com", SAFE)


def test_out_of_window_denied():
    past = TimeWindow(start=NOW - timedelta(days=5), end=NOW - timedelta(days=1))
    assert not ok(make_scope(window=past), make_roe(3), "api.acme.com", SAFE)


def test_disallowed_test_type_denied():
    roe = make_roe(3, test_types=("recon_active",))  # web_owasp NOT permitted
    assert ok(make_scope(), roe, "api.acme.com", SAFE)  # recon_active is fine
    assert not ok(make_scope(), roe, "api.acme.com", INTRUSIVE)  # web_owasp -> denied


def test_destructive_requires_explicit_optin():
    # level 3 => max intensity INTRUSIVE, destructive OFF.
    assert not ok(make_scope(), make_roe(3), "api.acme.com", DESTRUCTIVE)
    # level 4 => DESTRUCTIVE opted in.
    assert ok(make_scope(), make_roe(4), "api.acme.com", DESTRUCTIVE)


def test_exploitation_capability_required():
    # level 2 => INTRUSIVE but no EXPLOITATION capability.
    assert not ok(make_scope(), make_roe(2), "api.acme.com", EXPLOIT)
    # level 3 => EXPLOITATION granted.
    assert ok(make_scope(), make_roe(3), "api.acme.com", EXPLOIT)


def test_intensity_within_dial_allows():
    assert ok(make_scope(), make_roe(2), "api.acme.com", INTRUSIVE)
    assert not ok(make_scope(), make_roe(1), "api.acme.com", INTRUSIVE)  # level 1 => SAFE only


def test_exclusion_still_wins_under_roe():
    scope = make_scope(excludes=((MatchKind.DOMAIN_SUFFIX, "payments.acme.com"),))
    assert not ok(scope, make_roe(4), "payments.acme.com", EXPLOIT)
