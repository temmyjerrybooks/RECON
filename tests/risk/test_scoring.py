"""Risk scoring: determinism (load-bearing), severity dominance, exposure +
asset-importance modulation, explainability."""
from risk import RiskBand, Severity, score_finding

from .conftest import NOW, fv


def test_scoring_is_deterministic_same_inputs_same_score_and_reason():
    f = fv("F1", severity=Severity.CRITICAL, asset="vpn.acme.com", age_days=2)
    s1 = score_finding(f, now=NOW)
    s2 = score_finding(f, now=NOW)
    assert s1 == s2
    assert s1.score == s2.score and s1.rationale == s2.rationale


def test_severity_dominates_ranking():
    crit = score_finding(fv("F", severity=Severity.CRITICAL), now=NOW).score
    high = score_finding(fv("F", severity=Severity.HIGH), now=NOW).score
    med = score_finding(fv("F", severity=Severity.MEDIUM), now=NOW).score
    low = score_finding(fv("F", severity=Severity.LOW), now=NOW).score
    info = score_finding(fv("F", severity=Severity.INFO), now=NOW).score
    assert crit > high > med > low > info


def test_not_live_asset_lowers_risk():
    live = score_finding(fv("F", severity=Severity.HIGH, is_live=True), now=NOW).score
    dead = score_finding(fv("F", severity=Severity.HIGH, is_live=False), now=NOW).score
    assert dead < live


def test_recently_exposed_raises_risk():
    fresh = score_finding(fv("F", severity=Severity.MEDIUM, age_days=3), now=NOW).score
    plain = score_finding(fv("F", severity=Severity.MEDIUM), now=NOW).score  # no first_seen
    assert fresh > plain


def test_sensitive_asset_and_auth_surface_raise_risk():
    base = score_finding(fv("F", severity=Severity.HIGH, asset="static.acme.com"), now=NOW).score
    sensitive = score_finding(fv("F", severity=Severity.HIGH, asset="vpn.acme.com"), now=NOW).score
    auth = score_finding(fv("F", severity=Severity.HIGH, asset="app.acme.com/login"), now=NOW).score
    assert sensitive > base
    assert auth > base


def test_critical_live_lands_in_crit_band():
    s = score_finding(fv("F", severity=Severity.CRITICAL, asset="vpn.acme.com"), now=NOW)
    assert s.band is RiskBand.CRIT
    assert s.score >= 75


def test_rationale_is_explainable():
    s = score_finding(fv("F", severity=Severity.CRITICAL, asset="vpn.acme.com", is_live=False), now=NOW)
    assert "Critical" in s.rationale
    assert "not currently live" in s.rationale
    assert "vpn" in s.rationale
