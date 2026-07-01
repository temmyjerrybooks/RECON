"""Command execution seam.

The gated runner depends on this narrow `Executor` interface, never on subprocess
directly. That gives us two things:

  * `SubprocessExecutor` — the real thing, used ONLY on the active plane. It is never
    invoked by the offline test suite (no scanner binaries on the dev box).
  * `FixtureExecutor` — deterministic, records every invocation, returns canned tool
    output. The whole gate -> run -> parse -> observe -> audit pipeline is tested
    against fixtures, exactly as the passive collectors split fetch from parse.

Capturing tool invocations lets a test assert the load-bearing safety property:
a DENIED target's host NEVER appears in any argv the executor was asked to run.
"""
from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Optional, Union


@dataclass(frozen=True)
class CommandResult:
    argv: list[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


class Executor(ABC):
    @abstractmethod
    async def run(
        self, argv: list[str], *, timeout: Optional[float] = None, stdin: Optional[str] = None
    ) -> CommandResult:
        """Run a command and capture its output. Must never raise on a non-zero
        exit or a timeout — those are returned in the CommandResult (fail closed:
        the runner treats a bad result as 'no observations', not an exception)."""


class SubprocessExecutor(Executor):
    """Real subprocess execution — ACTIVE PLANE ONLY. Not used in the test suite."""

    async def run(
        self, argv: list[str], *, timeout: Optional[float] = None, stdin: Optional[str] = None
    ) -> CommandResult:
        start = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.PIPE if stdin is not None else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            return CommandResult(
                argv=list(argv),
                returncode=127,
                stdout="",
                stderr=f"tool not found: {argv[0]}",
                duration_ms=duration_ms,
            )
        timed_out = False
        try:
            out, err = await asyncio.wait_for(
                proc.communicate(stdin.encode() if stdin is not None else None), timeout=timeout
            )
        except asyncio.TimeoutError:
            timed_out = True
            proc.kill()
            out, err = await proc.communicate()
        duration_ms = int((time.monotonic() - start) * 1000)
        return CommandResult(
            argv=list(argv),
            returncode=proc.returncode if proc.returncode is not None else -1,
            stdout=out.decode("utf-8", "replace") if out else "",
            stderr=err.decode("utf-8", "replace") if err else "",
            duration_ms=duration_ms,
            timed_out=timed_out,
        )


@dataclass(frozen=True)
class Invocation:
    argv: list[str]
    stdin: Optional[str] = None


# A responder maps an (argv, stdin) to canned output. Return a str (stdout, rc=0)
# or a full CommandResult for control over exit code / stderr / timeout.
Responder = Callable[[list[str], Optional[str]], Union[str, CommandResult]]


class FixtureExecutor(Executor):
    """Deterministic offline executor. Records every invocation (argv AND stdin) in
    `.calls`, so a test can prove a denied target was never handed to a tool by ANY
    channel — many tools (dnsx, httpx, naabu) take their target list on stdin."""

    def __init__(self, responder: Optional[Responder] = None) -> None:
        self._responder = responder
        self.calls: list[Invocation] = []

    async def run(
        self, argv: list[str], *, timeout: Optional[float] = None, stdin: Optional[str] = None
    ) -> CommandResult:
        self.calls.append(Invocation(list(argv), stdin))
        if self._responder is None:
            return CommandResult(argv=list(argv), returncode=0, stdout="")
        out = self._responder(list(argv), stdin)
        if isinstance(out, CommandResult):
            return out
        return CommandResult(argv=list(argv), returncode=0, stdout=out)

    def contacted(self, token: str) -> bool:
        """True iff `token` appears in any executed argv OR stdin — proves whether a
        target was handed to a tool by any channel."""
        for inv in self.calls:
            if any(token in arg for arg in inv.argv):
                return True
            if inv.stdin and token in inv.stdin:
                return True
        return False
