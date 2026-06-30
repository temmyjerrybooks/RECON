"""nmap — active service detection (ActiveTool).

Confirms which ports/services are actually live on an ALREADY-AUTHORIZED host,
turning a bare IP/host into concrete service assets. `source="nmap"` is
PRESENCE-attesting (asset_graph.sources), so each open service enriches the graph
and participates in liveness.

fetch/parse split (mirrors DnsxTool): `build_invocation` just constructs the argv
(greppable output to stdout); `parse` is a pure function over the greppable lines
and is unit-testable against fixture output — no process, no network.
"""
from __future__ import annotations

from typing import Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class NmapTool(ActiveTool):
    spec = ActiveToolSpec(name="nmap", source="nmap", test_type="recon_active", timeout=600.0)

    def __init__(self, top_ports: int = 100, confidence: float = 0.9) -> None:
        self._top_ports = top_ports
        # Active service detection is strong evidence the service is real & live.
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        # -sV service/version detection; -Pn skip host-discovery ping (cloud hosts
        # often drop ICMP); -T4 reasonable pace; --top-ports keeps it light on a small
        # box; -oG - emits greppable output to stdout for a pure parse.
        argv = [
            "nmap", "-sV", "-Pn", "-T4",
            "--top-ports", str(self._top_ports),
            "-oG", "-",
            *targets,
        ]
        return ToolInvocation(argv=argv, stdin=None)

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        out: list[Observation] = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line.startswith("Host:") or "Ports:" not in line:
                continue
            # Greppable: "Host: <ip> (<rdns>)\tPorts: 22/open/tcp//ssh//OpenSSH..//, ..\t.."
            try:
                host = line.split("Host:", 1)[1].strip().split()[0]
                ports_seg = line.split("Ports:", 1)[1].split("\t")[0]
            except (IndexError, ValueError):
                continue
            for portspec in ports_seg.split(","):
                # fields: port/state/proto/owner/service/rpc/version
                fields = portspec.strip().split("/")
                if len(fields) < 5:
                    continue
                port, state, proto = fields[0], fields[1], fields[2]
                if state != "open" or not port.isdigit():
                    continue
                service = fields[4] or "unknown"
                version = fields[6].replace("|", " ").strip() if len(fields) > 6 else ""
                attrs: dict[str, object] = {"port": int(port), "proto": proto, "service": service}
                if version:
                    attrs["version"] = version
                out.append(
                    Observation(
                        organization_id=organization_id,
                        kind=AssetKind.SERVICE,
                        key=f"{host}:{port}",
                        source=self.spec.source,
                        confidence=self._confidence,
                        attributes=attrs,
                        engagement_id=engagement_id,
                    )
                )
        return out
