"""Certificate Transparency collector (crt.sh).

CT logs are the cleanest, highest-signal passive source: every publicly-trusted
certificate is logged, so issuance reveals subdomains without ever touching them.
This collector queries crt.sh (a PUBLIC aggregator) for an apex domain and turns
the certificate SANs into subdomain observations.

ZERO target contact: the only network call is to crt.sh for an in-scope apex
domain. Discovered subdomains are emitted as observations — never resolved or
fetched (that is Phase-5 active-plane work).

fetch/parse are separated so `parse` is unit-tested against fixture payloads with
no network.
"""
from __future__ import annotations

import re
from typing import Any, AsyncIterator, Awaitable, Callable, Iterator, Optional

from asset_graph import AssetKind, Observation

from .base import CollectionContext, Collector

# Injectable fetcher: apex domain -> list of crt.sh JSON records.
FetchFn = Callable[[str], Awaitable[list[dict[str, Any]]]]

# Conservative hostname validation (labels of letters/digits/hyphen, dot-joined).
_HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z]{2,63}$")

CRTSH_URL = "https://crt.sh/"


class CertificateTransparencyCollector(Collector):
    source = "crtsh"
    origin = "ct"

    def __init__(self, fetch: Optional[FetchFn] = None, *, confidence: float = 0.6) -> None:
        self._fetch: FetchFn = fetch or _default_fetch
        self.confidence = confidence

    async def collect(self, context: CollectionContext) -> AsyncIterator[Observation]:
        for domain in context.domains:
            apex = domain.strip().lower().lstrip("*.").rstrip(".")
            if not apex:
                continue
            records = await self._fetch(apex)
            seen: set[str] = set()
            for obs in self._parse(apex, records, context):
                if obs.key in seen:
                    continue  # per-run dedup; the writer also dedups across runs
                seen.add(obs.key)
                yield obs

    def _parse(
        self, apex: str, records: list[dict[str, Any]], context: CollectionContext
    ) -> Iterator[Observation]:
        """Pure: crt.sh records -> subdomain/domain Observations. Offline-testable."""
        for rec in records:
            issuer = rec.get("issuer_name")
            not_before = rec.get("not_before")
            not_after = rec.get("not_after")
            crt_id = rec.get("id")
            names = _names_in(rec)
            for host in names:
                if not _in_apex(host, apex):
                    continue  # defensive: crt.sh can return unrelated SANs
                kind = AssetKind.DOMAIN if host == apex else AssetKind.SUBDOMAIN
                yield Observation(
                    organization_id=context.organization_id,
                    kind=kind,
                    key=host,
                    source=self.source,
                    confidence=self.confidence,
                    engagement_id=context.engagement_id,
                    display_label=host,
                    attributes={
                        "via": "certificate_transparency",
                        "queried_domain": apex,
                        "issuer": issuer,
                        "not_before": not_before,
                        "not_after": not_after,
                        "crtsh_id": crt_id,
                    },
                )


def _names_in(rec: dict[str, Any]) -> list[str]:
    """Extract candidate hostnames from a crt.sh record (common_name + SANs)."""
    raw: list[str] = []
    cn = rec.get("common_name")
    if cn:
        raw.append(cn)
    nv = rec.get("name_value") or ""
    raw.extend(nv.split("\n"))
    out: list[str] = []
    for name in raw:
        host = (name or "").strip().lower().rstrip(".")
        if host.startswith("*."):
            host = host[2:]  # collapse wildcard to its base label
        if not host or "@" in host or " " in host:
            continue  # emails / junk
        if not _HOSTNAME.match(host):
            continue
        if host not in out:
            out.append(host)
    return out


def _in_apex(host: str, apex: str) -> bool:
    return host == apex or host.endswith("." + apex)


async def _default_fetch(apex: str) -> list[dict[str, Any]]:
    """Live fetch from crt.sh. Only ever called with an in-scope apex domain —
    NEVER with a discovered host. Imported lazily so httpx isn't needed for tests."""
    import httpx

    params = {"q": f"%.{apex}", "output": "json"}
    async with httpx.AsyncClient(timeout=30.0, headers={"User-Agent": "sentinel-recon/0.1"}) as client:
        resp = await client.get(CRTSH_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    return data if isinstance(data, list) else []
