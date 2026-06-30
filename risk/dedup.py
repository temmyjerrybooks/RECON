"""Finding dedup — collapse EQUIVALENT findings into one risk.

Two findings are the same risk when they are the same ISSUE on the same HOST: a CVE
found via different URLs/ports, or the same template across representations. The
canonical `risk_key = "<issue>@<host>"` makes that explicit:

  * issue  — a CVE id (from evidence or title) when present, else a title slug;
  * host   — `hostname_of(asset)`, so port/path/scheme differences collapse.

Grouping keeps the highest-scoring representative, counts occurrences, and records
every subsumed finding code — so the queue and the report show one ranked risk, not
five copies, without losing traceability.
"""
from __future__ import annotations

import re

from scope_engine.matching import hostname_of

from .models import FindingView, RiskItem, RiskScore

_CVE = re.compile(r"CVE-\d{4}-\d+", re.IGNORECASE)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60] or "issue"


def _issue_id(fv: FindingView) -> str:
    ev = fv.evidence or {}
    for key in ("cve_id", "template_id", "template-id"):
        val = ev.get(key)
        if val:
            m = _CVE.search(str(val))
            return m.group(0).upper() if m else str(val).strip().lower()
    m = _CVE.search(fv.title or "")
    if m:
        return m.group(0).upper()
    return _slug(fv.title)


def risk_key(fv: FindingView) -> str:
    return f"{_issue_id(fv)}@{hostname_of(fv.asset)}"


def group_risks(scored: list[tuple[FindingView, RiskScore]]) -> list[RiskItem]:
    """Group (finding, score) pairs by canonical risk identity -> ranked RiskItems."""
    groups: dict[str, list[tuple[FindingView, RiskScore]]] = {}
    for fv, sc in scored:
        groups.setdefault(risk_key(fv), []).append((fv, sc))

    items: list[RiskItem] = []
    for key, members in groups.items():
        # representative = highest score, tie-broken by code (lowest) for determinism
        members_sorted = sorted(members, key=lambda m: (-m[1].score, m[0].code))
        rep_fv, rep_sc = members_sorted[0]
        items.append(
            RiskItem(
                risk_key=key,
                code=rep_fv.code,
                severity=rep_fv.severity,
                band=rep_sc.band,
                score=rep_sc.score,
                title=rep_fv.title,
                asset=hostname_of(rep_fv.asset),
                rationale=rep_sc.rationale,
                status=rep_fv.status,
                occurrences=len(members),
                source_codes=sorted(m[0].code for m in members),
            )
        )
    items.sort(key=lambda it: (-it.score, it.risk_key))
    return items
