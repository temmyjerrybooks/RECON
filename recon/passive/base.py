"""Collector contract.

A collector turns ONE public dataset into a stream of `Observation`s for an
engagement's domains. Add a source = add a collector; the write path never changes.

Design split (so we can unit-test without a network):
  * `collect(context)` — async generator yielding Observations. May fetch the
    PUBLIC data source; must never touch a discovered target.
  * collectors keep their network `fetch` and pure `parse` separate, so `parse`
    can be tested against fixture payloads offline.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator

from asset_graph import Observation


@dataclass(frozen=True)
class CollectionContext:
    """What a collector needs to run for one engagement.

    `domains` are the apex/registered domains in scope to query the public source
    for. They come from the engagement's in-scope targets — the collector queries
    the PUBLIC dataset for these, it does not contact them.
    """

    organization_id: str
    domains: list[str]
    engagement_id: str | None = None
    extra: dict = field(default_factory=dict)


class Collector(ABC):
    #: stable provenance tag stamped on every observation (e.g. "crtsh").
    source: str
    #: data origin for the correlated-source confidence cap (see asset_graph.confidence).
    origin: str
    #: per-source confidence for observations this collector emits (0..1).
    confidence: float = 0.5

    @abstractmethod
    def collect(self, context: CollectionContext) -> AsyncIterator[Observation]:
        """Yield observations for the context's domains. Async generator."""
        raise NotImplementedError
