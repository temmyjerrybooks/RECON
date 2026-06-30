"""Display formatting shared by routers (window strings, relative ages, labels).
Pure functions — easy to unit test, no DB."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

_KIND_LABEL = {
    "client_pentest": "Client pentest",
    "client_audit": "Client audit",
    "bounty_program": "Bounty program",
    "vdp": "VDP",
    "internal_test": "Internal test",
}

_SEVERITY_RANK = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}


def kind_label(kind: str) -> str:
    return _KIND_LABEL.get(kind, kind.replace("_", " ").capitalize())


def severity_rank(name: str) -> int:
    return _SEVERITY_RANK.get(name, 99)


def window_str(rng: Any) -> str:
    """Format an asyncpg Range (tstzrange) like '01 Jul → 14 Jul 2026'.
    Open upper bound -> 'Open-ended'."""
    lower = getattr(rng, "lower", None)
    upper = getattr(rng, "upper", None)
    if lower is None or upper is None:
        return "Open-ended"
    return f"{lower:%d %b} → {upper:%d %b %Y}"


def jsonb_to_dict(value: Any) -> dict:
    """jsonb may arrive as a str (no codec registered on the pool) or an already-
    parsed dict. Normalize to a dict; never raise on malformed input."""
    if isinstance(value, str):
        import json

        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return value or {}


def humanize_age(when: Optional[datetime], *, now: Optional[datetime] = None) -> str:
    if when is None:
        return "—"
    now = now or datetime.now(timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    secs = int((now - when).total_seconds())
    if secs < 0:
        secs = 0
    if secs < 90:
        return "just now"
    mins = secs // 60
    if mins < 60:
        return f"{mins}m ago"
    hours = mins // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    return f"{days}d ago"
