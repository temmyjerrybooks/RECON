"""Risk engine: assess (rank+dedup) and assess_and_persist (writes per-finding scores)."""
from risk import InMemoryRiskStore, RiskEngine, Severity

from .conftest import ENG, NOW, fv


async def test_assess_and_persist_writes_per_finding_scores():
    store = InMemoryRiskStore()
    findings = [
        fv("F1", severity=Severity.CRITICAL, asset="203.0.113.42:8443", evidence={"template_id": "CVE-2024-0402"}),
        fv("F2", severity=Severity.HIGH, asset="203.0.113.42:9000", evidence={"template_id": "CVE-2024-0402"}),
        fv("F3", severity=Severity.LOW, asset="api.acme.com"),
    ]
    items = await RiskEngine(store).assess_and_persist(findings, engagement_id=ENG, now=NOW)

    # F1+F2 are the same CVE on the same host -> one risk item; F3 separate.
    assert len(items) == 2
    cve_item = next(it for it in items if it.risk_key.startswith("CVE-2024-0402"))
    assert cve_item.occurrences == 2

    # every finding got its own persisted score + the group's risk_key/occurrences
    assert set(store.rows) == {(ENG, "F1"), (ENG, "F2"), (ENG, "F3")}
    assert store.rows[(ENG, "F1")]["risk_key"] == "CVE-2024-0402@203.0.113.42"
    assert store.rows[(ENG, "F1")]["occurrences"] == 2
    assert store.rows[(ENG, "F2")]["occurrences"] == 2
    assert store.rows[(ENG, "F3")]["occurrences"] == 1
    assert store.rows[(ENG, "F1")]["risk_score"] >= store.rows[(ENG, "F3")]["risk_score"]


async def test_assess_is_idempotent_persist_overwrites_in_place():
    store = InMemoryRiskStore()
    findings = [fv("F1", severity=Severity.HIGH, asset="vpn.acme.com")]
    eng = RiskEngine(store)
    await eng.assess_and_persist(findings, engagement_id=ENG, now=NOW)
    await eng.assess_and_persist(findings, engagement_id=ENG, now=NOW)
    assert len(store.rows) == 1  # same key updated in place, not duplicated
