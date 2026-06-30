"""Confidence merging and attribute merging — the rollup math.

CONFIDENCE MERGE RULE (documented, per Phase-1 spec "don't just overwrite"):

  Treat each DISTINCT source as an independent witness. A source's vote is the
  confidence of its *latest* observation of the asset (re-seeing it doesn't make
  the same source count twice). Combine the per-source votes with a probabilistic
  OR (a.k.a. noisy-OR):

      merged = 1 - Π (1 - c_s)   for each distinct source s

  Properties this gives us, all of which we want:
    * Corroboration raises confidence: two independent sources at 0.6 -> 0.84.
    * Monotone & bounded: result is always in [max(c_s) .. 1], never below the
      most-confident single source, never above 1.
    * Order-independent and idempotent per source (latest vote replaces older).
    * One weak source can't drag a strong one down (no naive averaging).

This matches the append-only model: current confidence is *derived* from the
observation spine, never authored directly.

CORRELATED-SOURCE CAP (Phase 2): the OR-merge assumes sources are INDEPENDENT.
That's false for several real sources — crt.sh, Censys, and (often) Shodan all
surface the SAME Certificate-Transparency-derived hostname, so treating them as
three independent witnesses would inflate confidence past the actual evidence
(one CT origin). We therefore group sources by ORIGIN: within an origin, sources
are correlated and only the STRONGEST counts (max, not OR); across distinct
origins, the noisy-OR applies. `SOURCE_ORIGINS` maps a source to its origin; an
unregistered source is its own origin (treated as independent).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

# source -> data origin. Sources that share an origin are CORRELATED (they tend
# to derive from the same underlying dataset) and do not independently stack.
# Add a source here when a new collector draws from an existing origin.
SOURCE_ORIGINS: dict[str, str] = {
    "crtsh": "ct",          # Certificate Transparency aggregator
    "certstream": "ct",     # live CT stream — same origin as crt.sh
    "censys": "ct",         # Censys certs are CT-derived
    "shodan": "shodan",     # independent internet scan
    "passivedns": "passivedns",
    "wayback": "wayback",
}


def _clamp01(value: float) -> float:
    return 0.0 if value < 0 else 1.0 if value > 1 else float(value)


def origin_of(source: str, origins: Mapping[str, str] | None = None) -> str:
    """Resolve a source's origin; unknown sources are their own origin."""
    return (origins or SOURCE_ORIGINS).get(source, source)


def collapse_correlated(
    per_source: Mapping[str, float], origins: Mapping[str, str] | None = None
) -> dict[str, float]:
    """Collapse correlated sources to one vote per origin (the max within it)."""
    per_origin: dict[str, float] = {}
    for source, conf in per_source.items():
        origin = origin_of(source, origins)
        c = _clamp01(conf)
        if origin not in per_origin or c > per_origin[origin]:
            per_origin[origin] = c
    return per_origin


def merge_source_confidences(
    per_source: Mapping[str, float], origins: Mapping[str, str] | None = None
) -> float:
    """Origin-aware confidence merge: max within each origin, noisy-OR across
    origins. This is the rule the asset-graph writer applies. See module docstring.
    """
    return merge_confidence(collapse_correlated(per_source, origins).values())


def merge_confidence(per_source_confidence: Iterable[float]) -> float:
    """Combine per-distinct-source confidences via probabilistic OR.

    Pass the latest confidence for each distinct source (see module docstring).
    Empty input -> 0.0 (no evidence).
    """
    product = 1.0
    saw_any = False
    for c in per_source_confidence:
        saw_any = True
        product *= 1.0 - _clamp01(c)
    if not saw_any:
        return 0.0
    return _clamp01(1.0 - product)


def merge_attributes(existing: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    """Refresh the asset attribute bag with a new observation's attributes.

    Recursive dict merge; for scalars/lists the incoming (newer) value wins, but
    keys only ever present in `existing` are retained (we accumulate knowledge,
    never silently drop a fact a prior source contributed). The per-observation
    detail is still preserved verbatim on the immutable observation row — this is
    only the convenience rollup bag on the asset.
    """
    out: dict[str, Any] = dict(existing)
    for key, new_val in incoming.items():
        old_val = out.get(key)
        if isinstance(old_val, Mapping) and isinstance(new_val, Mapping):
            out[key] = merge_attributes(old_val, new_val)
        else:
            out[key] = new_val
    return out
