"""Triage queue: ranking, dedup, and idempotent re-scoring (no churn, operator
status preserved)."""
from asset_graph import AssetKind
from intel.feeds import CveRecord, FixtureCveFeed
from intel.triage import InMemoryTriageStore, build_triage, persist_triage

from .conftest import NOW, ORG, av, cv


async def test_build_ranks_by_score_and_dedupes_per_asset():
    assets = [
        av("vpn.acme.com", asset_id="v1", age_days=0.5),  # fresh + sensitive -> high
        av("api.acme.com", asset_id="a1", age_days=400),  # sensitive only -> low
        av("static.acme.com", asset_id="s1", age_days=400),  # nothing -> dropped
    ]
    ranked = await build_triage(assets, now=NOW)
    keys = [s.asset for s in ranked]
    assert keys == ["vpn.acme.com", "api.acme.com"]  # ranked, static dropped
    assert ranked[0].score >= ranked[1].score
    # one signal per asset (deduped by dedupe_key)
    assert len(set(s.dedupe_key for s in ranked)) == len(ranked)


async def test_reappeared_and_cve_coexist_with_asset_signals():
    assets = [
        av("203.0.113.42:8443", asset_id="svc1", kind=AssetKind.SERVICE,
           attributes={"product": "gitlab", "version": "16.8.1"}, age_days=400),
    ]
    changes = [cv("vpn.acme.com", detail={"reappeared": True}, asset_id="v1")]
    feed = FixtureCveFeed([CveRecord("CVE-2024-0402", "gitlab", "<=16.8.1", 9.9, "x")])
    ranked = await build_triage(assets, changes, now=NOW, cve_feed=feed)
    kinds = {s.kind for s in ranked}
    assert "reappeared" in kinds
    assert "cve_hypothesis" in kinds


async def test_persist_is_idempotent_and_preserves_status():
    store = InMemoryTriageStore()
    assets = [av("vpn.acme.com", asset_id="v1", age_days=0.5)]

    ranked = await build_triage(assets, now=NOW)
    await persist_triage(store, organization_id=ORG, engagement_id="e1", signals=ranked)
    assert len(store.rows) == 1

    # operator moves the signal along
    key = (ORG, ranked[0].dedupe_key)
    store.rows[key]["status"] = "investigating"

    # re-score the SAME inputs -> upsert in place: no new row, status preserved
    ranked2 = await build_triage(assets, now=NOW)
    await persist_triage(store, organization_id=ORG, engagement_id="e1", signals=ranked2)
    assert len(store.rows) == 1  # no churn
    assert store.rows[key]["status"] == "investigating"  # operator decision survives


async def test_dismissed_signal_stays_out_of_active_queue():
    store = InMemoryTriageStore()
    ranked = await build_triage([av("vpn.acme.com", asset_id="v1", age_days=0.5)], now=NOW)
    await persist_triage(store, organization_id=ORG, engagement_id="e1", signals=ranked)
    store.rows[(ORG, ranked[0].dedupe_key)]["status"] = "dismissed"
    assert store.queue(ORG) == []
