"""Intel — signal scoring, correlation, and the operator triage queue.

THE WALL (load-bearing): this package emits TRIAGE SIGNALS — ranked, explainable
HYPOTHESES — never findings and never an assertion that a vulnerability exists. A
confirmed vulnerability only comes into being after Phase 6/7 validation. CVE
correlation produces "may be affected by …" leads with a confidence and evidence.

intel/ READS the asset graph + feeds. It does NOT contact targets and invokes no
authorization gate (the gate fronts the active planes, Phases 5/6); no code path
here resolves or fetches a discovered host.
"""
from .correlation import CorrelationGroup, correlate, correlate_cve
from .feeds import CveFeed, CveRecord, FixtureCveFeed, default_cve_feed, version_matches
from .models import (
    AssetView,
    ChangeView,
    Factor,
    ScoredSignal,
    SignalClass,
    classify,
)
from .signals import SENSITIVE_KEYWORDS, score_asset, score_change
from .triage import (
    InMemoryTriageStore,
    PostgresTriageStore,
    TriageStore,
    build_triage,
    persist_triage,
)

__all__ = [
    "AssetView",
    "ChangeView",
    "Factor",
    "ScoredSignal",
    "SignalClass",
    "classify",
    "SENSITIVE_KEYWORDS",
    "score_asset",
    "score_change",
    "CorrelationGroup",
    "correlate",
    "correlate_cve",
    "CveFeed",
    "CveRecord",
    "FixtureCveFeed",
    "default_cve_feed",
    "version_matches",
    "build_triage",
    "persist_triage",
    "TriageStore",
    "InMemoryTriageStore",
    "PostgresTriageStore",
]
