"""Metasploit check-mode module wrapper.

This first Metasploit integration runs module `check`, not `run`/`exploit`, and
therefore acts as a RoE-gated validation probe. It refuses unsafe module/option
strings because msfconsole receives a command string via `-x`.
"""
from __future__ import annotations

import re
from typing import Optional

from recon.active.executor import CommandResult

from ..base import ExploitModule, ModuleSpec, ToolInvocation
from ..models import CandidateFinding, Severity, TestTarget
from ..roe import Capability, TestIntensity

_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_./:-]+$")
_SAFE_OPTION = re.compile(r"^[A-Z0-9_]+$")
_VULN = re.compile(
    r"(appears to be vulnerable|is vulnerable|check will likely be successful|the target is vulnerable)",
    re.I,
)


class MetasploitCheckModule(ExploitModule):
    def __init__(
        self,
        *,
        module_name: str,
        options: Optional[dict[str, str]] = None,
        severity: Severity = Severity.HIGH,
        timeout: float = 900.0,
    ) -> None:
        self._module_name = _safe_module(module_name)
        self._options = {_safe_option(k): _safe_value(v) for k, v in (options or {}).items()}
        self._severity = severity
        self.spec = ModuleSpec(
            name=f"metasploit-check:{self._module_name.rsplit('/', 1)[-1]}",
            source="metasploit",
            test_type="network_exploit",
            intensity=TestIntensity.INTRUSIVE,
            capabilities=frozenset({Capability.EXPLOITATION}),
            timeout=timeout,
            batch_size=1,
        )

    def build_invocation(self, targets: list[TestTarget]) -> ToolInvocation:
        if len(targets) != 1:
            raise ValueError("Metasploit check runs one authorized target per process")
        target = _safe_value(targets[0].target)
        commands = [f"use {self._module_name}", f"setg RHOSTS {target}"]
        commands.extend(f"setg {k} {v}" for k, v in sorted(self._options.items()))
        commands.extend(["check", "exit -y"])
        return ToolInvocation(argv=["msfconsole", "-q", "-x", "; ".join(commands)])

    def parse(self, result: CommandResult, targets: list[TestTarget]) -> list[CandidateFinding]:
        if not _VULN.search(result.stdout):
            return []
        target = targets[0].target if targets else ""
        return [
            CandidateFinding(
                title=f"Metasploit check confirmed {self._module_name}",
                severity=self._severity,
                asset=target,
                confirmed=True,
                evidence={"module": self._module_name, "stdout_excerpt": _excerpt(result.stdout)},
                signature=f"msf:{self._module_name}:{target}",
            )
        ]


def metasploit_check(**kwargs: object) -> MetasploitCheckModule:
    return MetasploitCheckModule(**kwargs)


def _safe_module(value: str) -> str:
    value = value.strip()
    if not value.startswith(("auxiliary/", "exploit/")) or not _SAFE_TOKEN.fullmatch(value):
        raise ValueError("unsafe Metasploit module name")
    return value


def _safe_option(value: str) -> str:
    value = value.strip().upper()
    if not _SAFE_OPTION.fullmatch(value):
        raise ValueError("unsafe Metasploit option name")
    return value


def _safe_value(value: str) -> str:
    value = str(value).strip()
    if not value or not _SAFE_TOKEN.fullmatch(value):
        raise ValueError("unsafe Metasploit option value")
    return value


def _excerpt(text: str, limit: int = 3000) -> str:
    return "\n".join(line for line in text.splitlines() if line.strip())[:limit]
