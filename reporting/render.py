"""Markdown report renderer — pure and deterministic.

Renders a professional, defensible deliverable: an authorization header (the legal
framing), an executive summary, then each finding ranked by risk with its captured
(already-redacted) evidence, the OPERATOR-AUTHORED reproduction (never auto-generated
exploit steps), original remediation guidance, and audit references.
"""
from __future__ import annotations

from typing import Iterable

from risk import Severity

from .models import ReportContext, ReportFinding
from .remediation import remediation_for

_SEVERITY_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
_EVIDENCE_FIELDS = ["template_id", "matched_at", "matcher_name", "request", "response"]
_EVIDENCE_CAP = 600


def count_by_severity(findings: Iterable[ReportFinding]) -> dict[str, int]:
    counts = {s.value: 0 for s in _SEVERITY_ORDER}
    for f in findings:
        counts[f.severity.value] = counts.get(f.severity.value, 0) + 1
    return counts


def _ranked(findings: Iterable[ReportFinding]) -> list[ReportFinding]:
    return sorted(findings, key=lambda f: (-f.risk_score, f.code))


def _evidence_block(evidence: dict) -> str:
    lines = []
    for key in _EVIDENCE_FIELDS:
        val = evidence.get(key)
        if not val:
            continue
        text = str(val)
        if len(text) > _EVIDENCE_CAP:
            text = text[:_EVIDENCE_CAP] + " …[truncated]"
        lines.append(f"- **{key}**: `{text}`" if "\n" not in text else f"- **{key}**:\n\n```\n{text}\n```")
    return "\n".join(lines) if lines else "_No machine evidence captured._"


def render_markdown(context: ReportContext, findings: Iterable[ReportFinding]) -> str:
    findings = _ranked(findings)
    counts = count_by_severity(findings)
    out: list[str] = []

    # --- header ---------------------------------------------------------------
    out.append(f"# {context.title}\n")
    out.append(
        f"| Client | Engagement | Window | Generated |\n"
        f"|---|---|---|---|\n"
        f"| {context.client} | {context.engagement_name} | {context.window} "
        f"| {context.generated_at:%Y-%m-%d %H:%M UTC} |\n"
    )
    out.append(
        f"> **Authorization.** This assessment was conducted under the "
        f"{context.authorization_source} for engagement `{context.engagement_id}` "
        f"(Rules of Engagement level {context.roe_level}). Scope: {context.scope_summary}. "
        f"Every action — including each authorization decision — is recorded immutably "
        f"in the audit log (`audit_log`, engagement `{context.engagement_id}`).\n"
    )

    # --- executive summary ----------------------------------------------------
    out.append("## Executive summary\n")
    total = len(findings)
    counts_line = ", ".join(f"{counts[s.value]} {s.value.lower()}" for s in _SEVERITY_ORDER if counts[s.value])
    out.append(
        f"This engagement produced **{total} validated finding(s)**"
        + (f": {counts_line}." if counts_line else ".")
        + "\n"
    )
    if findings:
        out.append("Top risks:\n")
        for f in findings[:5]:
            out.append(f"- **[{f.risk_band} {f.risk_score}]** {f.code} — {f.title} ({f.severity.value}) · `{f.asset}`")
        out.append("")

    # --- findings -------------------------------------------------------------
    out.append("## Findings\n")
    if not findings:
        out.append("_No validated findings in scope for this report._\n")
    for f in findings:
        rem = remediation_for(f.title, f.evidence)
        occ = f" · {f.occurrences} occurrences" if f.occurrences > 1 else ""
        out.append(f"### [{f.risk_band} · risk {f.risk_score}] {f.code} — {f.title}\n")
        out.append(
            f"**Severity:** {f.severity.value}  **Asset:** `{f.asset}`  "
            f"**Status:** {f.status}  **Detected by:** {f.module}{occ}\n"
        )
        if f.risk_rationale:
            out.append(f"**Risk rationale.** {f.risk_rationale}\n")
        out.append("**Evidence (secrets redacted).**\n")
        out.append(_evidence_block(f.evidence) + "\n")
        out.append("**Reproduction.**\n")
        if f.reproduction and f.reproduction.strip():
            out.append(f.reproduction.strip() + "\n")
        else:
            out.append("_No reproduction recorded — operator to document. "
                       "(Reproduction steps are written by the operator; they are not auto-generated.)_\n")
        out.append(f"**Remediation.** {rem.guidance} (Reference: {rem.reference})\n")
        out.append(
            f"**Audit references.** See `audit_log` for engagement `{context.engagement_id}` "
            f"(actions `test.*.gate` / `.run` / `.finding`).\n"
        )
        out.append("---\n")

    # --- methodology ----------------------------------------------------------
    out.append("## Methodology & authorization\n")
    out.append(
        "Findings are produced only by validated, evidence-backed checks within the "
        "authorized scope and Rules of Engagement. Every active action is gated against "
        "the engagement's authorization record (scope + RoE) and logged; out-of-scope or "
        "RoE-disallowed actions are refused and recorded as denials. Remediation guidance "
        "is the assessor's own; external references are provided for further reading.\n"
    )
    return "\n".join(out).rstrip() + "\n"
