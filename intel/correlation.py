"""Correlation — group related signals and join external feeds.

Two jobs:
  * `correlate(assets)` groups assets that share a HOST, a CERTIFICATE, or a
    TECHNOLOGY+version, so related surface is investigated together (e.g. all hosts
    on one wildcard cert).
  * `correlate_cve(assets, feed)` joins a CVE feed against inventory technologies
    and emits HYPOTHESIS signals.

THE WALL: a CVE hit off a version banner is a LEAD, not a confirmed vulnerability.
Every emitted signal is worded "may be affected by …", carries a CONFIDENCE (we do
not know the banner is truthful or the instance reachable) and the EVIDENCE it rests
on, and never becomes a finding. Confirmation is Phase 6/7's job.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from asset_graph import AssetKind

from .feeds import CveFeed
from .models import AssetView, ScoredSignal, classify


@dataclass(frozen=True)
class CorrelationGroup:
    basis: str  # "host" | "certificate" | "technology"
    key: str  # the shared value
    asset_ids: list[str]
    assets: list[str]  # canonical keys


def _host_of(av: AssetView) -> Optional[str]:
    """The host an asset belongs to: the hostname, or the host part of ip:port /
    service / endpoint keys."""
    if av.kind in (AssetKind.DOMAIN, AssetKind.SUBDOMAIN, AssetKind.HOST, AssetKind.IP):
        return av.canonical_key
    key = av.canonical_key
    for sep in ("/", ":"):
        if sep in key:
            return key.split(sep, 1)[0]
    return key or None


def _tech_of(av: AssetView) -> Optional[str]:
    product = av.attributes.get("product") or av.attributes.get("tech")
    if av.kind is AssetKind.TECHNOLOGY and not product:
        product = av.canonical_key
    if not product:
        return None
    version = av.attributes.get("version")
    return f"{str(product).lower()} {version}".strip() if version else str(product).lower()


def _cert_of(av: AssetView) -> Optional[str]:
    return av.attributes.get("cert_fingerprint") or av.attributes.get("fingerprint")


def _group(assets: list[AssetView], basis: str, keyfn) -> list[CorrelationGroup]:
    buckets: dict[str, list[AssetView]] = {}
    for av in assets:
        k = keyfn(av)
        if k:
            buckets.setdefault(k, []).append(av)
    groups: list[CorrelationGroup] = []
    for k in sorted(buckets):
        members = buckets[k]
        if len(members) < 2:
            continue  # a "group" of one is not a correlation
        members = sorted(members, key=lambda a: a.canonical_key)
        groups.append(
            CorrelationGroup(
                basis=basis,
                key=k,
                asset_ids=[m.asset_id for m in members],
                assets=[m.canonical_key for m in members],
            )
        )
    return groups


def correlate(assets: list[AssetView]) -> list[CorrelationGroup]:
    """Group assets by shared certificate, technology, then host. Deterministic
    order; only groups with >= 2 members are returned."""
    out: list[CorrelationGroup] = []
    out += _group(assets, "certificate", _cert_of)
    out += _group(assets, "technology", _tech_of)
    out += _group(assets, "host", _host_of)
    return out


def _tech_inventory(av: AssetView) -> Optional[tuple[str, str]]:
    """(product, version) an asset advertises, if any — from a SERVICE banner,
    a TECHNOLOGY asset, or explicit tech/version attributes."""
    product = av.attributes.get("product") or av.attributes.get("tech")
    if av.kind is AssetKind.TECHNOLOGY and not product:
        product = av.canonical_key
    version = av.attributes.get("version")
    if not product or not version:
        return None
    return str(product), str(version)


async def correlate_cve(assets: list[AssetView], feed: CveFeed) -> list[ScoredSignal]:
    """Join a CVE feed against inventory technologies -> HYPOTHESIS signals only.

    Confidence is deliberately modest: the match rests on a (possibly stale or
    spoofed) version banner and says nothing about reachability or actual
    exploitability — that is for validation (Phase 6/7) to confirm or refute.
    """
    signals: list[ScoredSignal] = []
    for av in sorted(assets, key=lambda a: a.canonical_key):
        inv = _tech_inventory(av)
        if inv is None:
            continue
        product, version = inv
        for rec in await feed.match(product, version):
            # Score tracks potential CVSS severity (so a real lead ranks high) but
            # the WORDING keeps it a hypothesis. Hypotheses never auto-promote to a
            # finding — they earn a place at the top of the queue, nothing more.
            score = min(90, round(rec.cvss * 9))
            signals.append(
                ScoredSignal(
                    dedupe_key=f"cve:{rec.cve_id}:{av.asset_id or av.canonical_key}",
                    score=score,
                    severity_class=classify(score),
                    headline=f"{product} {version} may be affected by {rec.cve_id}",
                    rationale=(
                        f"Inventory banner suggests {product} {version}; {rec.cve_id} "
                        f"(CVSS {rec.cvss}) affects {rec.affected}. HYPOTHESIS — confirm by "
                        f"validation before treating as real."
                    ),
                    asset=av.canonical_key,
                    kind="cve_hypothesis",
                    evidence={
                        "cve_id": rec.cve_id,
                        "product": product,
                        "version": version,
                        "affected": rec.affected,
                        "cvss": rec.cvss,
                        "basis": "version banner (unconfirmed)",
                    },
                    asset_id=av.asset_id,
                    confidence=0.45,  # banner-based lead, unconfirmed
                )
            )
    return signals
