"""Collector → Phase-1 writer: provenance lands on assets; reruns are idempotent."""
from recon.passive import CertificateTransparencyCollector, CollectionContext, run_collector

from .conftest import ORG


def _ctx():
    return CollectionContext(organization_id=ORG, domains=["acme.com"], engagement_id="e1")


async def test_run_populates_assets_with_provenance(store, writer, fake_crtsh_fetch):
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    res = await run_collector(collector, _ctx(), writer)

    assert res.observations == 5
    assert res.new_assets == 5
    assert store.asset_count() == 5

    by_key = {}
    for aid in res.asset_ids:
        a = await store.get_asset(aid)
        by_key[a.canonical_key] = a
    api = by_key["api.acme.com"]
    assert api.attributes["via"] == "certificate_transparency"
    assert api.confidence == 0.6  # single source
    assert api.is_live is True


async def test_rerun_is_idempotent_on_assets(store, writer, fake_crtsh_fetch):
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    await run_collector(collector, _ctx(), writer)
    n_assets = store.asset_count()

    res2 = await run_collector(collector, _ctx(), writer)
    assert store.asset_count() == n_assets  # NO duplicate assets
    assert res2.new_assets == 0
    assert res2.updated_assets == 5
    # the immutable observation spine accumulates across runs (by design)
    assert store.observation_count() == 10
