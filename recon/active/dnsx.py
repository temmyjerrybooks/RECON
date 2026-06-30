"""dnsx — active DNS resolution (projectdiscovery).

Confirms which in-scope hostnames actually resolve and to what, turning passive
guesses into live, IP-backed assets. `source="dnsx"` is PRESENCE-attesting
(asset_graph.sources), so a resolved host enriches the asset (resolved_ip is a
MATERIAL attribute → a later diff pass flags an IP change) and participates in
liveness.

fetch/parse split: `build_invocation` just constructs the command (hosts on stdin,
JSON out); `parse` is pure over the JSON lines and is unit-tested against fixtures.
"""
from __future__ import annotations

import json
from typing import Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class DnsxTool(ActiveTool):
    spec = ActiveToolSpec(name="dnsx", source="dnsx", test_type="recon_active", timeout=120.0)

    def __init__(self, confidence: float = 0.85) -> None:
        # High confidence: active resolution is strong evidence the host is real.
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        # dnsx reads hosts from stdin; -json for structured output, -a/-cname for
        # records, -silent to keep stdout to data only.
        argv = ["dnsx", "-silent", "-json", "-a", "-cname", "-resp"]
        return ToolInvocation(argv=argv, stdin="\n".join(targets) + "\n")

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        out: list[Observation] = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            host = rec.get("host")
            if not host:
                continue
            attrs: dict[str, object] = {}
            a = rec.get("a") or []
            if a:
                attrs["resolved_ip"] = a[0]
                attrs["resolved_ips"] = a
            cname = rec.get("cname")
            if cname:
                attrs["cname"] = cname[0] if isinstance(cname, list) else cname
            if rec.get("status_code"):
                attrs["dns_status"] = rec["status_code"]
            out.append(
                Observation(
                    organization_id=organization_id,
                    kind=AssetKind.SUBDOMAIN,
                    key=host,
                    source=self.spec.source,
                    confidence=self._confidence,
                    attributes=attrs,
                    engagement_id=engagement_id,
                )
            )
        return out
