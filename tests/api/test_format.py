"""Unit tests for the pure display helpers (no DB / FastAPI needed)."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from api._format import humanize_age, kind_label, severity_rank, window_str

UTC = timezone.utc


def test_kind_label_maps_known_and_falls_back():
    assert kind_label("client_pentest") == "Client pentest"
    assert kind_label("bounty_program") == "Bounty program"
    assert kind_label("something_new") == "Something new"


def test_severity_rank_orders_high_to_low():
    names = ["Low", "Critical", "Info", "High", "Medium"]
    assert sorted(names, key=severity_rank) == ["Critical", "High", "Medium", "Low", "Info"]


def test_window_str_open_ended_and_bounded():
    assert window_str(SimpleNamespace(lower=datetime(2026, 7, 1, tzinfo=UTC), upper=None)) == "Open-ended"
    s = window_str(
        SimpleNamespace(lower=datetime(2026, 7, 1, tzinfo=UTC), upper=datetime(2026, 7, 14, tzinfo=UTC))
    )
    assert s == "01 Jul → 14 Jul 2026"


def test_humanize_age_buckets():
    now = datetime(2026, 6, 18, 12, 0, tzinfo=UTC)
    assert humanize_age(now - timedelta(seconds=10), now=now) == "just now"
    assert humanize_age(now - timedelta(minutes=6), now=now) == "6m ago"
    assert humanize_age(now - timedelta(hours=2), now=now) == "2h ago"
    assert humanize_age(now - timedelta(days=2), now=now) == "2d ago"
    assert humanize_age(None, now=now) == "—"
