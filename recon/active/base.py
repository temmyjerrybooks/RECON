"""Active-tool contract.

An `ActiveTool` wraps an established external binary (dnsx, httpx, naabu, nmap …)
as two pure, testable halves — mirroring the passive collectors' fetch/parse split:

  * `build_invocation(targets)` — the exact command (argv + optional stdin) to run
    against an ALREADY-AUTHORIZED set of targets. It never decides scope; the runner
    has gated every target before this is called.
  * `parse(result)` — turn captured tool output into `Observation`s. Pure: unit-
    tested against fixture output, no process, no network.

`spec.source` is the provenance tag stamped on observations and MUST be registered
PRESENCE in `asset_graph.sources` (active probes attest current state). `spec.test_type`
is the scope test type the runner enforces before contacting anything.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from asset_graph import Observation

from .executor import CommandResult


@dataclass(frozen=True)
class ActiveToolSpec:
    name: str  # 'dnsx'
    source: str  # provenance tag (must be PRESENCE in asset_graph.sources)
    test_type: str  # scope test type required to run, e.g. 'recon_active'
    timeout: float = 120.0
    # None means "hand every authorized target to the tool at once". Tools that
    # can only operate safely on one URL/host per process (for example ffuf) set
    # this to 1, while keeping the same per-target gate in the runner.
    batch_size: Optional[int] = None


@dataclass(frozen=True)
class ToolInvocation:
    argv: list[str]
    stdin: Optional[str] = None


class ActiveTool(ABC):
    spec: ActiveToolSpec

    @abstractmethod
    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        """Command to run against the authorized `targets`. No scope decisions here."""

    @abstractmethod
    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        """Pure parse of tool output -> observations. No process/network."""
