"""CT (crt.sh) collector: parse fixture payloads into observations. No network."""
from asset_graph import AssetKind
from recon.passive import CertificateTransparencyCollector, CollectionContext

from .conftest import ORG


async def _collect(collector, **ctx_kw):
    ctx = CollectionContext(organization_id=ORG, domains=["acme.com"], engagement_id="e1", **ctx_kw)
    return [o async for o in collector.collect(ctx)]


async def test_extracts_in_apex_hosts_only(fake_crtsh_fetch):
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    obs = await _collect(collector)
    keys = {o.key for o in obs}
    assert keys == {"acme.com", "api.acme.com", "shop.acme.com", "www.shop.acme.com", "mail.acme.com"}
    # out-of-apex SAN, email, and the wildcard literal are all excluded
    assert "cdn.partner-cdn.net" not in keys
    assert all("@" not in k and "*" not in k for k in keys)


async def test_apex_is_domain_subs_are_subdomain(fake_crtsh_fetch):
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    by_key = {o.key: o for o in await _collect(collector)}
    assert by_key["acme.com"].kind is AssetKind.DOMAIN
    assert by_key["api.acme.com"].kind is AssetKind.SUBDOMAIN
    assert by_key["www.shop.acme.com"].kind is AssetKind.SUBDOMAIN


async def test_observations_carry_full_provenance(fake_crtsh_fetch):
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    by_key = {o.key: o for o in await _collect(collector)}
    o = by_key["api.acme.com"]
    assert o.source == "crtsh"
    assert o.confidence == 0.6
    assert o.engagement_id == "e1"
    assert o.attributes["via"] == "certificate_transparency"
    assert o.attributes["queried_domain"] == "acme.com"
    assert o.attributes["issuer"]
    assert o.attributes["crtsh_id"]


async def test_per_run_dedup(fake_crtsh_fetch):
    # api.acme.com appears in two certs in the fixture -> one observation per run.
    collector = CertificateTransparencyCollector(fetch=fake_crtsh_fetch())
    obs = await _collect(collector)
    assert sum(1 for o in obs if o.key == "api.acme.com") == 1
