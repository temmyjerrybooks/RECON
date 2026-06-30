from __future__ import annotations

from scripts.active_agent import (
    _claimed_from_status,
    _scope_from_snapshot,
    _should_pause_for_critical,
    claim,
)


def test_pause_on_critical_before_operator_approval() -> None:
    job = {"status": "running", "claimed_from_status": "queued"}

    assert _should_pause_for_critical(job, 1) is True


def test_approved_job_does_not_pause_again_on_critical() -> None:
    job = {"status": "running", "claimed_from_status": "approved"}

    assert _should_pause_for_critical(job, 1) is False


def test_claimed_from_status_falls_back_for_older_rows() -> None:
    job = {"status": "approved"}

    assert _claimed_from_status(job) == "approved"
    assert _should_pause_for_critical(job, 1) is False


async def test_claim_returns_previous_status_in_result() -> None:
    class FakeConn:
        sql = ""
        args: tuple[object, ...] = ()

        async def fetchrow(self, sql: str, *args: object):
            self.sql = sql
            self.args = args
            return None

    conn = FakeConn()

    await claim(conn, "eng-1", "agent-1")

    assert "status AS claimed_from_status" in conn.sql
    assert "RETURNING j.*, next_job.claimed_from_status" in conn.sql
    assert conn.args == ("eng-1", "agent-1")


def test_scope_snapshot_derives_tool_target_pools() -> None:
    snap = {
        "targets": [
            {"disposition": "include", "match_type": "domain_suffix", "pattern": "*.acme.com"},
            {"disposition": "include", "match_type": "exact", "pattern": "https://api.acme.com/search?q=1"},
            {"disposition": "include", "match_type": "ip_address", "pattern": "203.0.113.5"},
            {"disposition": "include", "match_type": "cidr", "pattern": "203.0.113.0/24"},
            {"disposition": "exclude", "match_type": "exact", "pattern": "payments.acme.com"},
        ]
    }

    scope, domain_seeds, probe_targets, web_targets = _scope_from_snapshot("eng-1", snap)

    assert len(scope.targets) == 5
    assert domain_seeds == ["acme.com", "api.acme.com"]
    assert probe_targets == ["api.acme.com", "203.0.113.5", "203.0.113.0/24"]
    assert web_targets == ["acme.com", "https://api.acme.com/search?q=1", "203.0.113.5"]
