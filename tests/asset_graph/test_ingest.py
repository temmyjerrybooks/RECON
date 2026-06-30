"""Asset-graph write path — the Phase 1 acceptance criteria as assertions.

Acceptance: ingesting the same asset from two sources creates ONE asset row, TWO
observation rows, and a MERGED confidence; dedup, rollup, and edge creation
covered. Idempotency: re-running creates no duplicate asset/edge rows.
"""
from datetime import datetime, timezone

from asset_graph import AssetKind, EdgeKind, EdgeObservation


# --------------------------- dedup + rollup ---------------------------------


async def test_same_asset_two_sources_one_row_two_obs_merged_conf(store, writer, make_obs):
    r1 = await writer.upsert_observation(make_obs(source="crtsh", confidence=0.6))
    r2 = await writer.upsert_observation(make_obs(source="shodan", confidence=0.6))

    # ONE asset, TWO observations
    assert r1.asset_id == r2.asset_id
    assert r1.asset_created is True and r2.asset_created is False
    assert store.asset_count() == 1
    assert store.observation_count(r1.asset_id) == 2

    # merged confidence (noisy-OR of two independent sources), > either source
    asset = await store.get_asset(r1.asset_id)
    assert asset.confidence > 0.6
    assert abs(asset.confidence - 0.84) < 1e-9


async def test_different_shapes_same_source_dedup_to_one_asset(store, writer, make_obs):
    await writer.upsert_observation(make_obs(key="API.Acme.com"))
    await writer.upsert_observation(make_obs(key="https://api.acme.com/login"))
    await writer.upsert_observation(make_obs(key="api.acme.com:443"))
    assert store.asset_count() == 1


async def test_repeated_same_source_does_not_inflate_confidence(store, writer, make_obs):
    # Same source re-observing must NOT count as independent corroboration.
    early = datetime(2026, 6, 1, tzinfo=timezone.utc)
    late = datetime(2026, 6, 2, tzinfo=timezone.utc)
    await writer.upsert_observation(make_obs(source="crtsh", confidence=0.6, observed_at=early))
    r = await writer.upsert_observation(make_obs(source="crtsh", confidence=0.7, observed_at=late))
    asset = await store.get_asset(r.asset_id)
    # latest vote from the single source wins; confidence stays that source's value
    assert abs(asset.confidence - 0.7) < 1e-9
    assert store.observation_count(r.asset_id) == 2  # spine still records both


async def test_temporal_bounds_track_extremes_even_out_of_order(store, writer, make_obs):
    early = datetime(2026, 6, 1, tzinfo=timezone.utc)
    late = datetime(2026, 6, 10, tzinfo=timezone.utc)
    # Ingest the LATER observation first, then a backfilled earlier one.
    await writer.upsert_observation(make_obs(observed_at=late))
    r = await writer.upsert_observation(make_obs(source="shodan", observed_at=early))
    asset = await store.get_asset(r.asset_id)
    assert asset.last_seen == late  # never regresses to the older observation
    assert asset.first_seen == early  # backfilled earlier obs pulls first_seen back


async def test_attribute_bag_merges_across_observations(store, writer, make_obs):
    await writer.upsert_observation(make_obs(source="crtsh", attributes={"san": ["a.acme.com"]}))
    r = await writer.upsert_observation(
        make_obs(source="censys", attributes={"issuer": "LE", "san": ["b.acme.com"]})
    )
    asset = await store.get_asset(r.asset_id)
    assert asset.attributes == {"san": ["b.acme.com"], "issuer": "LE"}


async def test_idempotent_reingest_no_duplicate_assets(store, writer, make_obs):
    for _ in range(5):
        await writer.upsert_observation(make_obs(source="crtsh"))
    assert store.asset_count() == 1
    assert store.observation_count() == 5  # spine accumulates by design


async def test_distinct_kinds_are_distinct_assets(store, writer, make_obs):
    await writer.upsert_observation(make_obs(key="acme.com", kind=AssetKind.DOMAIN))
    await writer.upsert_observation(make_obs(key="acme.com", kind=AssetKind.SUBDOMAIN))
    assert store.asset_count() == 2


# ------------------------------- edges --------------------------------------


def _edge(make_obs) -> EdgeObservation:
    return EdgeObservation(
        src=make_obs(key="api.acme.com", kind=AssetKind.SUBDOMAIN, source="dnsx"),
        dst=make_obs(key="203.0.113.5", kind=AssetKind.IP, source="dnsx"),
        kind=EdgeKind.RESOLVES_TO,
        source="dnsx",
        confidence=0.8,
        attributes={"rrtype": "A"},
    )


async def test_edge_creates_endpoints_and_one_edge(store, writer, make_obs):
    res = await writer.upsert_edge(_edge(make_obs))
    assert store.asset_count() == 2  # subdomain + ip
    assert store.edge_count() == 1
    assert res.edge_created is True
    assert res.src.asset_id != res.dst.asset_id


async def test_edge_reingest_is_idempotent(store, writer, make_obs):
    first = await writer.upsert_edge(_edge(make_obs))
    second = await writer.upsert_edge(_edge(make_obs))
    assert first.edge_id == second.edge_id
    assert second.edge_created is False
    assert store.asset_count() == 2
    assert store.edge_count() == 1


async def test_edge_attributes_merge_on_reingest(store, writer, make_obs):
    await writer.upsert_edge(_edge(make_obs))
    e2 = EdgeObservation(
        src=make_obs(key="api.acme.com", kind=AssetKind.SUBDOMAIN, source="dnsx"),
        dst=make_obs(key="203.0.113.5", kind=AssetKind.IP, source="dnsx"),
        kind=EdgeKind.RESOLVES_TO,
        source="dnsx",
        attributes={"ttl": 60},
    )
    res = await writer.upsert_edge(e2)
    edge = await store.get_edge(res.edge_id)
    assert edge.attributes == {"rrtype": "A", "ttl": 60}
