"""Passive recon — continuous breadth, zero target contact.

Each collector pulls from a PUBLIC dataset (CT logs, passive DNS, archives, …)
and emits `Observation`s into the Phase-1 asset-graph write path. Collectors may
talk to the public data source (e.g. crt.sh); they MUST NOT contact a discovered
target — resolving or fetching a discovered host is active-plane work (Phase 5).
There is no authorization gate at this layer by design (it sits in front of
Phases 5/6).
"""
from .base import CollectionContext, Collector
from .crtsh import CertificateTransparencyCollector
from .runner import CollectionResult, run_collector

__all__ = [
    "Collector",
    "CollectionContext",
    "CertificateTransparencyCollector",
    "run_collector",
    "CollectionResult",
]
