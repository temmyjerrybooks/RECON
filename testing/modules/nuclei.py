"""nuclei — template-driven detection AND exploitation (projectdiscovery).

nuclei is the platform's primary proof-of-exploitability engine: a template MATCH
is itself the validation (the matcher fired against the real response), so a parsed
result is a CONFIRMED candidate, with the matched request/response as evidence.

Two presets express the RoE dial through ONE wrapper:

  * `nuclei_exposures()` — SAFE: misconfigurations, exposed panels, tech/CVE
    DETECTION via non-intrusive templates. No exploitation capability needed.
  * `nuclei_exploits()`  — INTRUSIVE + EXPLOITATION: runs exploit/intrusive
    templates, so the gate requires the engagement to have opted into EXPLOITATION.

Both pass the orchestrator's rate cap through to nuclei (`-rate-limit`). Targets are
read from stdin and results emitted as JSONL; `parse` is pure over those lines.
"""
from __future__ import annotations

from typing import Optional

from recon.active.executor import CommandResult

from ..base import ExploitModule, ModuleSpec, ToolInvocation
from ..models import CandidateFinding, TestTarget, normalize_severity
from ..roe import Capability, TestIntensity

# nuclei template tags per preset (selection only — not exploit code).
_EXPOSURE_TAGS = "exposure,misconfig,misconfiguration,default-login,panel,tech"
_EXPLOIT_TAGS = "cve,rce,sqli,lfi,ssrf,injection,intrusive"


class NucleiModule(ExploitModule):
    def __init__(self, spec: ModuleSpec, *, tags: str, rate_per_min: Optional[int] = None) -> None:
        self.spec = spec
        self._tags = tags
        self._rate_per_min = rate_per_min

    def applies_to(self, target: TestTarget) -> bool:
        # nuclei tests web-ish surface: hosts, endpoints/URLs, services.
        if target.kind in (None, "host", "subdomain", "domain", "endpoint", "service", "ip"):
            return True
        return False

    def build_invocation(self, targets: list[TestTarget]) -> ToolInvocation:
        argv = ["nuclei", "-jsonl", "-silent", "-disable-update-check", "-tags", self._tags]
        if self._rate_per_min:
            argv += ["-rate-limit", str(self._rate_per_min)]
        stdin = "\n".join(t.target for t in targets) + "\n"
        return ToolInvocation(argv=argv, stdin=stdin)

    def parse(self, result: CommandResult, targets: list[TestTarget]) -> list[CandidateFinding]:
        import json

        out: list[CandidateFinding] = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            info = rec.get("info") or {}
            template_id = rec.get("template-id") or rec.get("templateID") or info.get("name") or "nuclei"
            matched_at = rec.get("matched-at") or rec.get("host") or ""
            name = info.get("name") or template_id
            severity = normalize_severity(info.get("severity", "info"))
            evidence = {
                "template_id": template_id,
                "matched_at": matched_at,
                "matcher_name": rec.get("matcher-name"),
                "type": rec.get("type"),
                "request": rec.get("request"),
                "response": rec.get("response"),
                "curl_command": rec.get("curl-command"),
            }
            # A nuclei match is a confirmation: the template's matcher fired against
            # the live response. So `confirmed=True`.
            out.append(
                CandidateFinding(
                    title=name,
                    severity=severity,
                    asset=matched_at or (targets[0].target if targets else ""),
                    confirmed=True,
                    evidence={k: v for k, v in evidence.items() if v is not None},
                    signature=str(template_id),
                )
            )
        return out


def nuclei_exposures(*, rate_per_min: Optional[int] = None) -> NucleiModule:
    """SAFE detection preset — no exploitation capability required."""
    spec = ModuleSpec(
        name="nuclei-exposures",
        source="nuclei",
        test_type="recon_active",
        intensity=TestIntensity.SAFE,
    )
    return NucleiModule(spec, tags=_EXPOSURE_TAGS, rate_per_min=rate_per_min)


def nuclei_exploits(*, rate_per_min: Optional[int] = None) -> NucleiModule:
    """INTRUSIVE exploit preset — gated behind the EXPLOITATION RoE opt-in."""
    spec = ModuleSpec(
        name="nuclei-exploits",
        source="nuclei",
        test_type="web_owasp",
        intensity=TestIntensity.INTRUSIVE,
        capabilities=frozenset({Capability.EXPLOITATION}),
    )
    return NucleiModule(spec, tags=_EXPLOIT_TAGS, rate_per_min=rate_per_min)
