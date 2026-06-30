"""ffuf - gated content discovery.

ffuf is single-target by nature, so this tool opts into batch_size=1. The runner
still gates every target first; denied URLs never reach argv/stdin.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from asset_graph import AssetKind, Observation

from .base import ActiveTool, ActiveToolSpec, ToolInvocation
from .executor import CommandResult


class FfufContentTool(ActiveTool):
    spec = ActiveToolSpec(
        name="ffuf-content",
        source="ffuf",
        test_type="recon_active",
        timeout=600.0,
        batch_size=1,
    )

    def __init__(
        self,
        *,
        wordlist_path: str,
        rate_per_second: Optional[int] = None,
        confidence: float = 0.74,
    ) -> None:
        self._wordlist_path = wordlist_path
        self._rate_per_second = rate_per_second
        self._confidence = confidence

    def build_invocation(self, targets: list[str]) -> ToolInvocation:
        if len(targets) != 1:
            raise ValueError("ffuf content discovery runs one authorized target per process")
        target = _with_fuzz(targets[0])
        argv = [
            "ffuf",
            "-w",
            self._wordlist_path,
            "-u",
            target,
            "-json",
            "-noninteractive",
            "-s",
        ]
        if self._rate_per_second:
            argv += ["-rate", str(self._rate_per_second)]
        return ToolInvocation(argv=argv)

    def parse(
        self, result: CommandResult, *, organization_id: str, engagement_id: Optional[str]
    ) -> list[Observation]:
        records = _records(result.stdout)
        out: list[Observation] = []
        for rec in records:
            url = str(rec.get("url") or rec.get("input", {}).get("url") or "").strip()
            if not url:
                continue
            attrs = {
                "status_code": rec.get("status") or rec.get("status_code"),
                "length": rec.get("length"),
                "words": rec.get("words"),
                "lines": rec.get("lines"),
                "content_type": rec.get("content-type") or rec.get("content_type"),
                "redirect_location": rec.get("redirectlocation") or rec.get("redirect_location"),
            }
            out.append(
                Observation(
                    organization_id=organization_id,
                    kind=AssetKind.ENDPOINT,
                    key=url,
                    source=self.spec.source,
                    confidence=self._confidence,
                    attributes={k: v for k, v in attrs.items() if v not in (None, "", [], {})},
                    engagement_id=engagement_id,
                )
            )
        return out


def _with_fuzz(target: str) -> str:
    target = target.strip()
    if "FUZZ" in target:
        return target
    base = target if "://" in target else f"https://{target}"
    return base.rstrip("/") + "/FUZZ"


def _records(stdout: str) -> list[dict[str, Any]]:
    stdout = stdout.strip()
    if not stdout:
        return []
    try:
        value = json.loads(stdout)
    except ValueError:
        value = None
    if isinstance(value, dict) and isinstance(value.get("results"), list):
        return [r for r in value["results"] if isinstance(r, dict)]
    records: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            records.append(rec)
    return records
