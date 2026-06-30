"""Report generation + in-memory persistence idempotency."""
from reporting import InMemoryReportStore, ReportFormat, ReportGenerator
from risk import Severity

from .conftest import ENG, ORG, context, rf


async def test_build_produces_report_with_counts_and_body():
    rpt = ReportGenerator().build(
        context(),
        [rf("F-1", severity=Severity.CRITICAL), rf("F-2", severity=Severity.HIGH, risk_score=68, risk_band="high")],
    )
    assert rpt.format is ReportFormat.MARKDOWN
    assert rpt.finding_count == 2
    assert rpt.severity_counts["Critical"] == 1 and rpt.severity_counts["High"] == 1
    assert "validated finding(s)" in rpt.summary
    assert rpt.body.startswith("# ")
    assert rpt.code.startswith("R-2026-")


async def test_save_is_idempotent_on_dedupe_key():
    store = InMemoryReportStore()
    gen = ReportGenerator()
    rpt = gen.build(context(), [rf("F-1")], dedupe_key="summary")
    await store.save(organization_id=ORG, engagement_id=ENG, report=rpt)
    await store.save(organization_id=ORG, engagement_id=ENG, report=rpt)
    assert len(store.rows) == 1  # same (engagement, dedupe_key) updated in place


async def test_report_code_is_stable_for_same_engagement_and_kind():
    gen = ReportGenerator()
    a = gen.build(context(), [rf("F-1")], dedupe_key="summary")
    b = gen.build(context(), [rf("F-1"), rf("F-2")], dedupe_key="summary")
    assert a.code == b.code  # stable id across regenerations of the same report
