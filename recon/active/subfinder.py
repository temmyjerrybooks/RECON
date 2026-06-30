"""subfinder - subdomain discovery (ProjectDiscovery).

subfinder queries third-party/public data sources, but the input domains are still
authorization-gated before invocation. Parsed subdomains are fed into the asset
graph as SUBDOMAIN observations.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class SubfinderTool(ActiveTool):
    spec = ActiveToolSpec(name="subfinder", source="subfinder", test_type="recon_active", timeout=600.0)

    def __init__(self, *, all_sources: bool = False, confidence: float = 0.72) -> None:
        self._all_sources = all_sources
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        argv = [
            "subfinder",
            "-silent",
            "-oJ",
            "-cs",
            "-disable-update-check",
            "-d",
            ",".join(targets),
        ]
        if self._all_sources:
            argv.insert(-2, "-all")
        return ToolInvocation(argv=argv)

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        out: list[Observation] = []
        for line in result.stdout.splitlines():
            host, attrs = _parse_line(line)
            if not host:
                continue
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


def _parse_line(line: str) -> tuple[str, dict[str, Any]]:
    line = line.strip()
    if not line:
        return "", {}
    try:
        rec = json.loads(line)
    except ValueError:
        return (line, {}) if " " not in line else ("", {})
    if not isinstance(rec, dict):
        return "", {}
    host = str(rec.get("host") or rec.get("subdomain") or "").strip()
    sources = rec.get("sources") or rec.get("source")
    return host, {"sources": sources} if sources else {}
