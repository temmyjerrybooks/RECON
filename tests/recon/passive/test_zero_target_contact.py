"""Safety: the passive collector contacts ONLY the public source for in-scope apex
domains — never a discovered target. This is the load-bearing property of the
passive plane (§3): discovered hosts are emitted as observations, not fetched."""
from asset_graph import AssetKind
from recon.passive import CertificateTransparencyCollector, CollectionContext

from .conftest import ORG


async def test_only_fetches_inscope_apex_never_discovered_hosts(fake_crtsh_fetch):
    fetch = fake_crtsh_fetch()
    collector = CertificateTransparencyCollector(fetch=fetch)
    ctx = CollectionContext(organization_id=ORG, domains=["acme.com"], engagement_id="e1")

    obs = [o async for o in collector.collect(ctx)]

    # The ONLY thing fetched is the in-scope apex domain we were told to query.
    assert fetch.calls == ["acme.com"]
    # DISCOVERED subdomains are emitted as observations but NEVER fetched/contacted.
    discovered_subs = {o.key for o in obs if o.kind is AssetKind.SUBDOMAIN}
    assert discovered_subs  # sanity: we did discover subdomains
    assert discovered_subs.isdisjoint(fetch.calls)


async def test_wildcard_domain_normalized_before_fetch(fake_crtsh_fetch):
    fetch = fake_crtsh_fetch()
    collector = CertificateTransparencyCollector(fetch=fetch)
    ctx = CollectionContext(organization_id=ORG, domains=["*.acme.com"], engagement_id="e1")
    _ = [o async for o in collector.collect(ctx)]
    assert fetch.calls == ["acme.com"]  # "*." stripped, queried as the apex
