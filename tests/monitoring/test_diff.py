"""Diff / liveness engine: NEW / CHANGED / REMOVED / REAPPEARED + anti-flap."""
import pytest

from asset_graph import AssetKind
from monitoring.collect import collect_and_reconcile
from monitoring.models import ChangeType

from .conftest import FakeCollector, obs


def _types(result):
    return [e.change_type for e in result.events]


async def test_new_subdomain_between_runs_emits_exactly_one_new(store, collector, context):
    collector.batch = [obs("api.acme.com")]
    r1 = await collect_and_reconcile(collector, context, store)
    assert _types(r1) == [ChangeType.NEW]

    # second run, same surface -> NO new event (idempotent)
    collector.batch = [obs("api.acme.com")]
    r2 = await collect_and_reconcile(collector, context, store)
    assert r2.events == []
    # exactly one NEW total across the asset's history
    news = [e for e in store.change_events() if e.change_type is ChangeType.NEW]
    assert len(news) == 1


async def test_removed_when_successful_run_misses_a_covered_asset(store, collector, context):
    collector.batch = [obs("api.acme.com"), obs("vpn.acme.com")]
    await collect_and_reconcile(collector, context, store)

    # next successful sweep no longer sees vpn -> REMOVED + not-live
    collector.batch = [obs("api.acme.com")]
    r2 = await collect_and_reconcile(collector, context, store)

    removed = [e for e in r2.events if e.change_type is ChangeType.REMOVED]
    assert len(removed) == 1 and removed[0].asset == "vpn.acme.com"

    # vpn flipped not-live; api stayed live
    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is False
    assert by_key["api.acme.com"].is_live is True


async def test_failed_run_does_not_remove_anything(store, collector, context):
    collector.batch = [obs("api.acme.com"), obs("vpn.acme.com")]
    await collect_and_reconcile(collector, context, store)

    # a source outage: collector raises -> run recorded failed, NO reconcile
    collector.batch = []
    collector.boom = True
    with pytest.raises(RuntimeError):
        await collect_and_reconcile(collector, context, store)

    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is True  # NOT flapped to removed
    assert by_key["api.acme.com"].is_live is True
    # the failed run is recorded as such
    assert any(r["status"] == "failed" for r in store._runs.values())


async def test_changed_on_material_attribute(store, collector, context):
    svc = "10.0.0.1:8443"
    collector.batch = [obs(svc, kind=AssetKind.SERVICE, attributes={"banner": "nginx/1.24"})]
    await collect_and_reconcile(collector, context, store)

    collector.batch = [obs(svc, kind=AssetKind.SERVICE, attributes={"banner": "nginx/1.27"})]
    r2 = await collect_and_reconcile(collector, context, store)

    changed = [e for e in r2.events if e.change_type is ChangeType.CHANGED]
    assert len(changed) == 1
    assert "banner" in changed[0].detail["changed"]


async def test_volatile_attribute_change_is_not_flagged(store, collector, context):
    svc = "10.0.0.2:443"
    collector.batch = [obs(svc, kind=AssetKind.SERVICE, attributes={"banner": "h", "crtsh_id": 1})]
    await collect_and_reconcile(collector, context, store)

    collector.batch = [obs(svc, kind=AssetKind.SERVICE, attributes={"banner": "h", "crtsh_id": 2})]
    r2 = await collect_and_reconcile(collector, context, store)
    assert [e for e in r2.events if e.change_type is ChangeType.CHANGED] == []


async def test_historical_source_miss_does_not_remove(store, context):
    """A historical/append-only source (CT) 'missing' an asset is NOT evidence of
    absence — crt.sh returns logged certs forever — so it must never drive REMOVED."""
    ct = FakeCollector(source="crtsh", origin="ct")
    ct.batch = [obs("api.acme.com", source="crtsh"), obs("vpn.acme.com", source="crtsh")]
    await collect_and_reconcile(ct, context, store)

    # CT runs again and no longer returns vpn -> must NOT remove it.
    ct.batch = [obs("api.acme.com", source="crtsh")]
    r2 = await collect_and_reconcile(ct, context, store)

    assert [e for e in r2.events if e.change_type is ChangeType.REMOVED] == []
    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is True


async def test_presence_miss_removes_despite_historical_sight(store, context):
    """An asset covered by a PRESENCE source (passive DNS) that misses it goes
    REMOVED even though a HISTORICAL source (CT) still 'sees' it — the historical
    sight must not veto the removal."""
    ct = FakeCollector(source="crtsh", origin="ct")
    dns = FakeCollector(source="passivedns", origin="passivedns")

    # CT discovers vpn (creates the asset, historical provenance).
    ct.batch = [obs("vpn.acme.com", source="crtsh")]
    await collect_and_reconcile(ct, context, store)
    # Passive DNS also sees it live (presence provenance).
    dns.batch = [obs("vpn.acme.com", source="passivedns")]
    await collect_and_reconcile(dns, context, store)
    # CT runs again and STILL returns vpn (historical sight persists forever).
    ct.batch = [obs("vpn.acme.com", source="crtsh")]
    await collect_and_reconcile(ct, context, store)

    # Passive DNS run now misses vpn -> REMOVED despite CT's lingering sight.
    dns.batch = []
    r = await collect_and_reconcile(dns, context, store)

    removed = [e for e in r.events if e.change_type is ChangeType.REMOVED]
    assert [e.asset for e in removed] == ["vpn.acme.com"]
    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is False


async def test_reappearance_flips_live_and_emits_changed(store, collector, context):
    collector.batch = [obs("api.acme.com"), obs("vpn.acme.com")]
    await collect_and_reconcile(collector, context, store)
    collector.batch = [obs("api.acme.com")]
    await collect_and_reconcile(collector, context, store)  # vpn removed

    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is False

    # vpn comes back in a later successful sweep
    collector.batch = [obs("api.acme.com"), obs("vpn.acme.com")]
    r3 = await collect_and_reconcile(collector, context, store)

    by_key = {a.canonical_key: a for a in store._assets.values()}
    assert by_key["vpn.acme.com"].is_live is True
    assert any(
        e.change_type is ChangeType.CHANGED and e.detail.get("reappeared")
        for e in r3.events
    )
