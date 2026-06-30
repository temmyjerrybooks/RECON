"""Dedup: equivalent findings collapse to one risk; the canonical key is issue@host."""
from risk import RiskEngine, Severity, group_risks, risk_key, score_finding

from .conftest import NOW, fv


def _scored(*findings):
    return [(f, score_finding(f, now=NOW)) for f in findings]


def test_same_cve_same_host_different_url_collapses():
    a = fv("F1", severity=Severity.CRITICAL, asset="https://203.0.113.42:8443/x",
           evidence={"template_id": "CVE-2024-0402"})
    b = fv("F2", severity=Severity.HIGH, asset="203.0.113.42:9000/y",
           evidence={"template_id": "CVE-2024-0402"})
    items = group_risks(_scored(a, b))
    assert len(items) == 1
    it = items[0]
    assert it.risk_key == "CVE-2024-0402@203.0.113.42"
    assert it.occurrences == 2
    assert it.source_codes == ["F1", "F2"]
    assert it.code == "F1"  # representative = highest score (Critical)
    assert it.severity is Severity.CRITICAL


def test_same_cve_different_host_stays_separate():
    a = fv("F1", asset="203.0.113.42", evidence={"template_id": "CVE-2024-0402"})
    b = fv("F2", asset="api.acme.com", evidence={"template_id": "CVE-2024-0402"})
    items = group_risks(_scored(a, b))
    assert len(items) == 2


def test_cve_recognized_from_title_when_not_in_evidence():
    a = fv("F1", title="Account takeover via CVE-2023-7028", asset="gitlab.acme.com")
    assert risk_key(a) == "CVE-2023-7028@gitlab.acme.com"


def test_non_cve_findings_keyed_by_title_slug():
    a = fv("F1", title="Reflected XSS in search", asset="shop.acme.com")
    assert risk_key(a) == "reflected-xss-in-search@shop.acme.com"


def test_items_ranked_by_score_desc():
    low = fv("F1", severity=Severity.LOW, asset="a.acme.com", evidence={"template_id": "X"})
    crit = fv("F2", severity=Severity.CRITICAL, asset="b.acme.com", evidence={"template_id": "Y"})
    items = RiskEngine().assess([low, crit], now=NOW)
    assert [it.code for it in items] == ["F2", "F1"]
