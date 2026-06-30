"""naabu - active port discovery (ProjectDiscovery).

The wrapper parses naabu JSONL or simple host:port lines into SERVICE
observations. Scope, rate-limit, and audit are handled by GatedActiveRunner.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class NaabuTool(ActiveTool):
    spec = ActiveToolSpec(name="naabu", source="naabu", test_type="recon_active", timeout=420.0)

    def __init__(
        self,
        *,
        top_ports: str = "100",
        packet_rate: Optional[int] = None,
        confidence: float = 0.88,
    ) -> None:
        self._top_ports = top_ports
        self._packet_rate = packet_rate
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        argv = [
            "naabu",
            "-silent",
            "-json",
            "-top-ports",
            self._top_ports,
            "-Pn",
            "-disable-update-check",
        ]
        if self._packet_rate:
            argv += ["-rate", str(self._packet_rate)]
        return ToolInvocation(argv=argv, stdin="\n".join(targets) + "\n")

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        out: list[Observation] = []
        for line in result.stdout.splitlines():
            parsed = _parse_line(line)
            if parsed is None:
                continue
            host, port, proto, attrs = parsed
            out.append(
                Observation(
                    organization_id=organization_id,
                    kind=AssetKind.SERVICE,
                    key=f"{host}:{port}/{proto}",
                    source=self.spec.source,
                    confidence=self._confidence,
                    attributes=attrs,
                    engagement_id=engagement_id,
                )
            )
        return out


def _parse_line(line: str) -> Optional[tuple[str, int, str, dict[str, Any]]]:
    line = line.strip()
    if not line:
        return None
    try:
        rec = json.loads(line)
    except ValueError:
        return _parse_host_port(line)
    if not isinstance(rec, dict):
        return None
    host = str(rec.get("host") or rec.get("ip") or "").strip()
    port_raw = rec.get("port")
    if not host or port_raw is None:
        return None
    try:
        port = int(port_raw)
    except (TypeError, ValueError):
        return None
    proto = str(rec.get("protocol") or rec.get("proto") or "tcp").strip().lower() or "tcp"
    attrs = {
        "host": host,
        "port": port,
        "proto": proto,
        "ip": rec.get("ip"),
        "tls": rec.get("tls"),
        "cdn": rec.get("cdn"),
    }
    return host, port, proto, {k: v for k, v in attrs.items() if v not in (None, "", [], {})}


def _parse_host_port(line: str) -> Optional[tuple[str, int, str, dict[str, Any]]]:
    host, sep, port_raw = line.rpartition(":")
    if not sep:
        return None
    try:
        port = int(port_raw)
    except ValueError:
        return None
    attrs = {"host": host, "port": port, "proto": "tcp"}
    return host, port, "tcp", attrs
