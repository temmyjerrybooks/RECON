"""Source attestation model — who gets a vote on LIVENESS.

A data source falls into one of two classes, and the distinction is load-bearing
for the diff loop (Phase 3) once a current-state collector (passive DNS) lands:

  * PRESENCE-attesting  — reflects CURRENT state, so a miss is evidence of ABSENCE.
    Passive DNS, active probes (dnsx/httpx/naabu/nmap), Shodan-style live scans.
    These — and ONLY these — may drive a REMOVED, and may veto one.

  * HISTORICAL / append-only — creates and corroborates surface but NEVER "misses"
    what it once saw. Certificate Transparency (crt.sh/certstream/Censys certs) and
    web archives return historical records forever; crt.sh handing back a cert it
    logged a year ago is NOT evidence the host is still up.

Why this exists (the failure it prevents): the Phase-3 REMOVED check vetoes a
removal if any source's latest successful run still "sees" the asset. Without the
PRESENCE/HISTORICAL split, a HISTORICAL source (CT) would ALWAYS still "see" every
host it ever logged, making it a *permanent veto* on REMOVED. The moment passive
DNS lands, the surface could only ever grow — an invisible failure. So liveness is
the exclusive province of presence-attesting sources: historical sources enrich
the graph but get ZERO vote on whether something is still live.

Fail-safe default: an UNREGISTERED source is treated as HISTORICAL (non-attesting).
That way an unmodeled source can never make authorized attack surface silently
disappear (a false REMOVED hides surface the operator should still be testing —
the more dangerous direction). Give a source a liveness vote by registering it
PRESENCE explicitly. Active/probe collectors added in Phases 5/6 must register here.
"""
from __future__ import annotations

from enum import Enum


class Attestation(str, Enum):
    PRESENCE = "presence"      # current-state: a miss attests absence
    HISTORICAL = "historical"  # append-only: never "misses" what it once saw


# source -> attestation class. Mirror the origins in `confidence.SOURCE_ORIGINS`,
# but the axis is different: origin is about confidence correlation, attestation is
# about liveness voting. A source can be its own origin yet still be historical.
SOURCE_ATTESTATION: dict[str, Attestation] = {
    # Certificate Transparency family — append-only public logs.
    "crtsh": Attestation.HISTORICAL,
    "certstream": Attestation.HISTORICAL,
    "censys": Attestation.HISTORICAL,
    # Web archive — append-only history.
    "wayback": Attestation.HISTORICAL,
    # Current-state passive + active sources — a miss is meaningful.
    "passivedns": Attestation.PRESENCE,
    "shodan": Attestation.PRESENCE,   # live internet scan reflecting current exposure
    "dnsx": Attestation.PRESENCE,     # active resolver (Phase 5)
    "httpx": Attestation.PRESENCE,    # active HTTP probe (Phase 5)
    "naabu": Attestation.PRESENCE,    # active port scan (Phase 5)
    "nmap": Attestation.PRESENCE,     # active service detection (Phase 5)
    "ffuf": Attestation.PRESENCE,        # active content discovery
    "subfinder": Attestation.HISTORICAL, # third-party/public subdomain enumeration
}

# Fail-safe: unknown sources do NOT attest presence (see module docstring).
_DEFAULT = Attestation.HISTORICAL


def attestation_of(source: str) -> Attestation:
    return SOURCE_ATTESTATION.get(source, _DEFAULT)


def attests_presence(source: str) -> bool:
    """True iff this source reflects current state and may participate in liveness
    (drive or veto a REMOVED). Historical/append-only and unregistered sources -> False."""
    return attestation_of(source) is Attestation.PRESENCE


def presence_sources() -> list[str]:
    """The explicit allowlist of presence-attesting sources — used to filter the
    liveness veto query to sources that may actually attest absence."""
    return [s for s, a in SOURCE_ATTESTATION.items() if a is Attestation.PRESENCE]
