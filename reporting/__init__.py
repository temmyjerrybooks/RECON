"""Reporting & remediation (Phase 8) — the client/program-ready deliverable.

Renders validated, risk-scored findings into a defensible Markdown report (PDF
optional): authorization header, executive summary, ranked findings with redacted
evidence + OPERATOR-AUTHORED reproduction (never auto-generated exploits) + original
remediation guidance (one reference per source, no copyrighted blocks) + audit refs.
"""
from .generate import (
    InMemoryReportStore,
    PostgresReportStore,
    ReportGenerator,
    ReportStore,
    render_pdf,
    report_code,
)
from .models import Report, ReportContext, ReportFinding, ReportFormat
from .remediation import Remediation, classify, remediation_for
from .render import count_by_severity, render_markdown

__all__ = [
    "Report",
    "ReportContext",
    "ReportFinding",
    "ReportFormat",
    "ReportGenerator",
    "ReportStore",
    "InMemoryReportStore",
    "PostgresReportStore",
    "render_pdf",
    "report_code",
    "Remediation",
    "classify",
    "remediation_for",
    "render_markdown",
    "count_by_severity",
]
