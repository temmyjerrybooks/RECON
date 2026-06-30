"""Active recon — gated, established-tool wrappers that CONTACT targets.

⚠ Every target contact goes through `GatedActiveRunner`, which calls
`scope_engine.authorize_active_test` per target (exclusions win, fail closed) before
anything runs, and audits every allow AND deny. These run on the ACTIVE PLANE only
(separate, attributable egress); the passive plane never executes them.
"""
from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .dnsx import DnsxTool
from .executor import (
    CommandResult,
    Executor,
    FixtureExecutor,
    Invocation,
    SubprocessExecutor,
)
from .ffuf import FfufContentTool
from .httpx import HttpxTool
from .naabu import NaabuTool
from .nmap import NmapTool
from .ratelimit import NullRateLimiter, RateLimiter
from .runner import ActiveRunResult, GatedActiveRunner
from .subfinder import SubfinderTool

__all__ = [
    "ActiveTool",
    "ActiveToolSpec",
    "ToolInvocation",
    "DnsxTool",
    "FfufContentTool",
    "HttpxTool",
    "NaabuTool",
    "NmapTool",
    "SubfinderTool",
    "CommandResult",
    "Executor",
    "FixtureExecutor",
    "Invocation",
    "SubprocessExecutor",
    "RateLimiter",
    "NullRateLimiter",
    "ActiveRunResult",
    "GatedActiveRunner",
]
