"""sqlmap - RoE-gated SQL injection validation.

This wrapper is intentionally non-destructive: it uses sqlmap for confirmation
and evidence, but does not enable data dumping, OS shell, file writes, or tamper
chains. The orchestrator gates every target by scope + RoE before invocation.
"""
from __future__ import annotations

import re
from typing import Optional

from recon.active.executor import CommandResult

from ..base import ExploitModule, ModuleSpec, ToolInvocation
from ..models import CandidateFinding, Severity, TestTarget
from ..roe import Capability, TestIntensity

_VULN = re.compile(r"\b(is vulnerable|appears to be injectable|sqlmap identified)\b", re.I)
_PARAM = re.compile(r"Parameter:\s*([^\s(]+)", re.I)
_DBMS = re.compile(r"back-end DBMS:\s*(.+)", re.I)


class SqlmapModule(ExploitModule):
    def __init__(
        self,
        *,
        level: int = 2,
        risk: int = 1,
        output_dir: Optional[str] = None,
        timeout: float = 900.0,
    ) -> None:
        self._level = max(1, min(5, int(level)))
        self._risk = max(1, min(3, int(risk)))
        self._output_dir = output_dir
        self.spec = ModuleSpec(
            name="sqlmap-sqli",
            source="sqlmap",
            test_type="web_owasp",
            intensity=TestIntensity.INTRUSIVE,
            capabilities=frozenset({Capability.EXPLOITATION}),
            timeout=timeout,
            batch_size=1,
        )

    def applies_to(self, target: TestTarget) -> bool:
        if target.kind in ("endpoint", "url"):
            return True
        return target.target.startswith(("http://", "https://"))

    def build_invocation(self, targets: list[TestTarget]) -> ToolInvocation:
        if len(targets) != 1:
            raise ValueError("sqlmap runs one authorized URL per process")
        target = targets[0].target
        argv = [
            "sqlmap",
            "-u",
            target,
            "--batch",
            "--smart",
            "--level",
            str(self._level),
            "--risk",
            str(self._risk),
            "--disable-coloring",
            "--answers",
            "follow=N,quit=Y",
        ]
        if self._output_dir:
            argv += ["--output-dir", self._output_dir]
        return ToolInvocation(argv=argv)

    def parse(self, result: CommandResult, targets: list[TestTarget]) -> list[CandidateFinding]:
        if not _VULN.search(result.stdout):
            return []
        target = targets[0].target if targets else ""
        parameter = _first(_PARAM, result.stdout)
        dbms = _first(_DBMS, result.stdout)
        evidence = {
            "target": target,
            "parameter": parameter,
            "dbms": dbms,
            "stdout_excerpt": _excerpt(result.stdout),
        }
        title = f"SQL injection confirmed{f' in {parameter}' if parameter else ''}"
        return [
            CandidateFinding(
                title=title,
                severity=Severity.HIGH,
                asset=target,
                confirmed=True,
                evidence={k: v for k, v in evidence.items() if v},
                signature=f"sqli:{parameter or target}",
            )
        ]


def sqlmap_sqli(**kwargs: object) -> SqlmapModule:
    return SqlmapModule(**kwargs)


def _first(pattern: re.Pattern[str], text: str) -> str:
    match = pattern.search(text)
    return match.group(1).strip() if match else ""


def _excerpt(text: str, limit: int = 3000) -> str:
    return "\n".join(line for line in text.splitlines() if line.strip())[:limit]
