"""Report generation + persistence.

`ReportGenerator.build` assembles a deterministic Markdown report from risk-scored
findings. `ReportStore` persists it (idempotent on (engagement_id, dedupe_key) so a
regenerated report updates in place). PDF is optional and lazily-imported — Markdown
is always available; PDF is an active-/deploy-time nicety, not a hard dependency.
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional

from .models import Report, ReportContext, ReportFinding, ReportFormat
from .render import count_by_severity, render_markdown


def report_code(engagement_id: str, dedupe_key: str, *, year: int) -> str:
    digest = hashlib.sha1(f"{engagement_id}:{dedupe_key}".encode()).hexdigest()[:6].upper()
    return f"R-{year}-{digest}"


class ReportGenerator:
    def build(
        self,
        context: ReportContext,
        findings: Iterable[ReportFinding],
        *,
        dedupe_key: str = "summary",
    ) -> Report:
        findings = list(findings)
        body = render_markdown(context, findings)
        counts = count_by_severity(findings)
        total = len(findings)
        present = ", ".join(f"{n} {sev.lower()}" for sev, n in counts.items() if n)
        summary = f"{total} validated finding(s)" + (f": {present}." if present else ".")
        return Report(
            code=report_code(context.engagement_id, dedupe_key, year=context.generated_at.year),
            title=context.title,
            format=ReportFormat.MARKDOWN,
            finding_count=total,
            severity_counts=counts,
            summary=summary,
            body=body,
            dedupe_key=dedupe_key,
        )


def render_pdf(markdown_body: str) -> bytes:
    """Best-effort Markdown->PDF. Lazily imports optional deps; raises a clear error
    if they aren't installed (PDF is optional — Markdown is the guaranteed format)."""
    try:
        import markdown as md  # type: ignore
        from weasyprint import HTML  # type: ignore
    except Exception as exc:  # pragma: no cover - exercised only where deps exist
        raise RuntimeError(
            "PDF rendering requires the optional 'markdown' + 'weasyprint' packages; "
            "Markdown output is always available without them."
        ) from exc
    html = md.markdown(markdown_body, extensions=["tables", "fenced_code"])
    return HTML(string=html).write_pdf()  # pragma: no cover


class ReportStore(ABC):
    @abstractmethod
    async def save(self, *, organization_id: str, engagement_id: str, report: Report) -> str:
        """Persist a report; return its code. Idempotent on (engagement_id, dedupe_key)."""


class InMemoryReportStore(ReportStore):
    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict[str, Any]] = {}

    async def save(self, *, organization_id: str, engagement_id: str, report: Report) -> str:
        self.rows[(engagement_id, report.dedupe_key)] = {
            "organization_id": organization_id,
            "engagement_id": engagement_id,
            "code": report.code,
            "title": report.title,
            "format": report.format.value,
            "finding_count": report.finding_count,
            "severity_counts": dict(report.severity_counts),
            "summary": report.summary,
            "body": report.body,
            "document_uri": report.document_uri,
            "dedupe_key": report.dedupe_key,
        }
        return report.code


class PostgresReportStore(ReportStore):
    def __init__(self, conn: Any) -> None:
        self._conn = conn

    async def save(self, *, organization_id: str, engagement_id: str, report: Report) -> str:
        import json

        await self._conn.execute(
            """
            INSERT INTO reports
                (organization_id, engagement_id, code, title, format, finding_count,
                 document_uri, body, summary, severity_counts, dedupe_key)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11)
            ON CONFLICT (engagement_id, dedupe_key) WHERE dedupe_key IS NOT NULL
            DO UPDATE SET
                title           = EXCLUDED.title,
                format          = EXCLUDED.format,
                finding_count   = EXCLUDED.finding_count,
                document_uri    = EXCLUDED.document_uri,
                body            = EXCLUDED.body,
                summary         = EXCLUDED.summary,
                severity_counts = EXCLUDED.severity_counts,
                generated_at    = now()
            """,
            organization_id,
            engagement_id,
            report.code,
            report.title,
            report.format.value,
            report.finding_count,
            report.document_uri,
            report.body,
            report.summary,
            json.dumps(report.severity_counts),
            report.dedupe_key,
        )
        return report.code
