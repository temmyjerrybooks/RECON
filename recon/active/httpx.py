"""httpx - active HTTP probing (ProjectDiscovery).

The runner gates every host/URL before this wrapper receives it. httpx then
confirms live web endpoints and emits endpoint observations with status, title,
server, content type, IP/CNAME, and detected technologies.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class HttpxTool(ActiveTool):
    spec = ActiveToolSpec(name="httpx", source="httpx", test_type="recon_active", timeout=240.0)

    def __init__(self, *, rate_per_min: Optional[int] = None, confidence: float = 0.9) -> None:
        self._rate_per_min = rate_per_min
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        argv = [
            "httpx",
            "-silent",
            "-json",
            "-status-code",
            "-title",
            "-tech-detect",
            "-web-server",
            "-content-length",
            "-content-type",
            "-location",
            "-ip",
            "-cname",
            "-probe",
            "-disable-update-check",
        ]
        if self._rate_per_min:
            argv += ["-rate-limit-minute", str(self._rate_per_min)]
        return ToolInvocation(argv=argv, stdin="\n".join(targets) + "\n")

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        out: list[Observation] = []
        for line in result.stdout.splitlines():
            rec = _json_record(line)
            if not rec:
                continue
            url = str(rec.get("url") or rec.get("final_url") or rec.get("input") or "").strip()
            if not url:
                continue
            attrs = _compact(
                {
                    "input": rec.get("input"),
                    "status_code": rec.get("status_code") or rec.get("status-code"),
                    "title": rec.get("title"),
                    "webserver": rec.get("webserver") or rec.get("web-server"),
                    "content_length": rec.get("content_length") or rec.get("content-length"),
                    "content_type": rec.get("content_type") or rec.get("content-type"),
                    "location": rec.get("location"),
                    "ip": rec.get("host") or rec.get("ip"),
                    "cname": rec.get("cname"),
                    "technologies": rec.get("tech"),
                    "failed": rec.get("failed"),
                }
            )
            out.append(
                Observation(
                    organization_id=organization_id,
                    kind=AssetKind.ENDPOINT,
                    key=url,
                    source=self.spec.source,
                    confidence=self._confidence,
                    attributes=attrs,
                    engagement_id=engagement_id,
                )
            )
        return out


def _json_record(line: str) -> dict[str, Any]:
    line = line.strip()
    if not line:
        return {}
    try:
        value = json.loads(line)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _compact(value: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in value.items() if v not in (None, "", [], {})}
