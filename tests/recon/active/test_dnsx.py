"""dnsx wrapper: invocation shape + pure parse over fixture JSON output."""
from asset_graph import AssetKind
from recon.active import CommandResult, DnsxTool

from .conftest import ORG

# A couple of dnsx -json lines (the fields the parser reads).
_FIXTURE = (
    '{"host":"api.acme.com","a":["203.0.113.5","203.0.113.6"],"status_code":"NOERROR"}\n'
    '{"host":"vpn.acme.com","cname":["edge.cdn.net"],"a":["203.0.113.9"],"status_code":"NOERROR"}\n'
    "\n"  # blank line tolerated
    "not-json-garbage\n"  # tolerated, skipped
)


def test_build_invocation_puts_targets_on_stdin():
    inv = DnsxTool().build_invocation(["api.acme.com", "vpn.acme.com"])
    assert inv.argv[0] == "dnsx" and "-json" in inv.argv
    assert "api.acme.com" in inv.stdin and "vpn.acme.com" in inv.stdin


def test_parse_emits_resolved_observations():
    res = CommandResult(argv=["dnsx"], returncode=0, stdout=_FIXTURE)
    obs = DnsxTool().parse(res, organization_id=ORG, engagement_id="e1")
    assert {o.key for o in obs} == {"api.acme.com", "vpn.acme.com"}
    api = next(o for o in obs if o.key == "api.acme.com")
    assert api.kind is AssetKind.SUBDOMAIN
    assert api.source == "dnsx"
    assert api.attributes["resolved_ip"] == "203.0.113.5"  # material attr -> drives CHANGED
    assert api.attributes["resolved_ips"] == ["203.0.113.5", "203.0.113.6"]
    vpn = next(o for o in obs if o.key == "vpn.acme.com")
    assert vpn.attributes["cname"] == "edge.cdn.net"


def test_parse_of_empty_output_is_empty():
    res = CommandResult(argv=["dnsx"], returncode=0, stdout="")
    assert DnsxTool().parse(res, organization_id=ORG, engagement_id="e1") == []
