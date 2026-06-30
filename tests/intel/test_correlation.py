"""Correlation: grouping by shared cert/tech, and CVE-join HYPOTHESES (THE WALL —
leads, not findings; worded as hypotheses, with confidence + evidence)."""
import pytest

from asset_graph import AssetKind
from intel.correlation import correlate, correlate_cve
from intel.feeds import FixtureCveFeed, CveRecord, version_matches

from .conftest import av


def test_correlate_groups_assets_sharing_a_certificate():
    assets = [
        av("a.acme.com", attributes={"cert_fingerprint": "AA:BB"}),
        av("b.acme.com", attributes={"cert_fingerprint": "AA:BB"}),
        av("c.acme.com", attributes={"cert_fingerprint": "CC:DD"}),
    ]
    groups = correlate(assets)
    cert_groups = [g for g in groups if g.basis == "certificate"]
    assert len(cert_groups) == 1
    assert sorted(cert_groups[0].assets) == ["a.acme.com", "b.acme.com"]


def test_correlate_groups_by_shared_technology():
    assets = [
        av("a.acme.com", kind=AssetKind.SERVICE, attributes={"product": "nginx", "version": "1.24"}),
        av("b.acme.com", kind=AssetKind.SERVICE, attributes={"product": "nginx", "version": "1.24"}),
    ]
    tech_groups = [g for g in correlate(assets) if g.basis == "technology"]
    assert len(tech_groups) == 1
    assert "nginx 1.24" == tech_groups[0].key


def test_version_matches_operators():
    assert version_matches("<=16.8.1", "16.8.1")
    assert version_matches("<=16.8.1", "16.7.0")
    assert not version_matches("<=16.8.1", "16.9.0")
    assert version_matches("16.8.1", "16.8.1")
    assert not version_matches("16.8.1", "16.8.2")
    assert version_matches("*", "anything-1.2")


async def test_cve_join_emits_hypothesis_not_finding():
    feed = FixtureCveFeed(
        [CveRecord("CVE-2024-0402", "gitlab", "<=16.8.1", 9.9, "illustrative")]
    )
    assets = [
        av(
            "203.0.113.42:8443",
            kind=AssetKind.SERVICE,
            attributes={"product": "GitLab", "version": "16.8.1"},
        )
    ]
    signals = await correlate_cve(assets, feed)
    assert len(signals) == 1
    s = signals[0]
    # Hypothesis wording — never asserts the vuln is real.
    assert "may be affected by" in s.headline
    assert "HYPOTHESIS" in s.rationale
    assert s.kind == "cve_hypothesis"
    assert s.confidence is not None and 0 < s.confidence < 1
    # Evidence carries what the lead rests on.
    assert s.evidence["cve_id"] == "CVE-2024-0402"
    assert s.evidence["version"] == "16.8.1"
    assert "unconfirmed" in s.evidence["basis"]


async def test_cve_join_no_match_for_unaffected_version():
    feed = FixtureCveFeed(
        [CveRecord("CVE-2024-0402", "gitlab", "<=16.8.1", 9.9, "illustrative")]
    )
    assets = [
        av("h.acme.com", kind=AssetKind.SERVICE, attributes={"product": "GitLab", "version": "17.0.0"})
    ]
    assert await correlate_cve(assets, feed) == []


async def test_cve_join_requires_a_version_banner():
    feed = FixtureCveFeed([CveRecord("CVE-2024-0402", "gitlab", "*", 9.9, "illustrative")])
    # No version attribute -> no inventory match -> no hypothesis (we don't guess).
    assets = [av("h.acme.com", kind=AssetKind.SERVICE, attributes={"product": "GitLab"})]
    assert await correlate_cve(assets, feed) == []
