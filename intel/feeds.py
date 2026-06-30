"""External-feed adapters for correlation. Currently: a CVE feed.

THE WALL: a CVE matched against an inventory banner is a LEAD, not a fact. We never
parse a feed into a finding. `correlation.correlate_cve` turns a match into a
hypothesis signal worded as such. The feed is PLUGGABLE and the tests use a
fixture, so the suite never depends on a live feed.

Version matching is intentionally small and pure (dotted-integer compare with a
few operators); a production deployment would swap in a CPE-aware matcher. The
bundled `default_cve_feed()` carries a handful of PUBLIC CVE facts (id + CVSS +
affected version) for the operator-facing demo — public identifiers, no copyrighted
text pasted.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class CveRecord:
    cve_id: str
    product: str  # normalized lower-case product name
    affected: str  # version spec: "1.2.3", "==1.2.3", "<=1.2.3", ">=1.2.3", "<1.2.3", "*"
    cvss: float
    summary: str


class CveFeed(ABC):
    @abstractmethod
    async def match(self, product: str, version: str) -> list[CveRecord]:
        """Return CVE records affecting (product, version). Pure lookup; no target contact."""


def _parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _cmp(a: str, b: str) -> int:
    ta, tb = _parse_version(a), _parse_version(b)
    n = max(len(ta), len(tb))
    ta += (0,) * (n - len(ta))
    tb += (0,) * (n - len(tb))
    return (ta > tb) - (ta < tb)


def version_matches(spec: str, version: str) -> bool:
    """True iff `version` satisfies the affected-version `spec`. Pure + testable."""
    spec = (spec or "").strip()
    version = (version or "").strip()
    if not version:
        return False
    if spec in ("*", ""):
        return True
    for op in ("<=", ">=", "==", "<", ">"):
        if spec.startswith(op):
            target = spec[len(op):].strip()
            c = _cmp(version, target)
            return {
                "<=": c <= 0,
                ">=": c >= 0,
                "==": c == 0,
                "<": c < 0,
                ">": c > 0,
            }[op]
    return _cmp(version, spec) == 0  # bare version => exact match


class FixtureCveFeed(CveFeed):
    """In-memory feed over a fixed record list — what tests and the demo use."""

    def __init__(self, records: list[CveRecord]) -> None:
        self._records = list(records)

    async def match(self, product: str, version: str) -> list[CveRecord]:
        p = (product or "").strip().lower()
        if not p:
            return []
        hits = [
            r for r in self._records if r.product == p and version_matches(r.affected, version)
        ]
        # Deterministic order: highest CVSS first, then CVE id.
        return sorted(hits, key=lambda r: (-r.cvss, r.cve_id))


# A tiny bundle of PUBLIC CVE facts for the demo / default deployment. Extend or
# replace with a real feed adapter in production.
_DEFAULT_RECORDS = [
    CveRecord("CVE-2024-0402", "gitlab", "<=16.8.1", 9.9,
              "Authenticated path traversal allowing arbitrary file write (illustrative)."),
    CveRecord("CVE-2023-7028", "gitlab", "<=16.7.1", 9.8,
              "Account takeover via password reset to arbitrary address (illustrative)."),
    CveRecord("CVE-2021-44228", "log4j", "<=2.14.1", 10.0,
              "Log4Shell — JNDI lookup remote code execution (illustrative)."),
    CveRecord("CVE-2022-1388", "f5-big-ip", "<=16.1.2", 9.8,
              "iControl REST authentication bypass (illustrative)."),
]


def default_cve_feed() -> FixtureCveFeed:
    return FixtureCveFeed(list(_DEFAULT_RECORDS))
