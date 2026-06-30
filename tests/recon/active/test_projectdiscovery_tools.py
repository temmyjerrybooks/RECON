"""ProjectDiscovery active wrappers: command shape + pure parsers."""
from asset_graph import AssetKind
from recon.active import CommandResult, HttpxTool, NaabuTool, SubfinderTool

from .conftest import ORG


def test_httpx_builds_json_probe_with_stdin_and_parses_endpoint():
    tool = HttpxTool(rate_per_min=120)
    inv = tool.build_invocation(["api.acme.com"])
    assert inv.argv[0] == "httpx"
    assert "-json" in inv.argv and "-rate-limit-minute" in inv.argv
    assert inv.stdin == "api.acme.com\n"

    stdout = (
        '{"url":"https://api.acme.com","input":"api.acme.com","status_code":200,'
        '"title":"API","webserver":"nginx","tech":["nginx","react"],"host":"203.0.113.5"}\n'
        "not-json\n"
    )
    obs = tool.parse(CommandResult(["httpx"], 0, stdout=stdout), organization_id=ORG, engagement_id="e1")
    assert len(obs) == 1
    assert obs[0].kind is AssetKind.ENDPOINT
    assert obs[0].key == "https://api.acme.com"
    assert obs[0].attributes["status_code"] == 200
    assert obs[0].attributes["technologies"] == ["nginx", "react"]


def test_naabu_builds_json_probe_and_parses_services():
    tool = NaabuTool(top_ports="1000", packet_rate=500)
    inv = tool.build_invocation(["203.0.113.5"])
    assert inv.argv[0] == "naabu"
    assert "-json" in inv.argv and "-top-ports" in inv.argv and "1000" in inv.argv
    assert inv.stdin == "203.0.113.5\n"

    stdout = '{"host":"203.0.113.5","ip":"203.0.113.5","port":443,"protocol":"tcp","tls":true}\n'
    obs = tool.parse(CommandResult(["naabu"], 0, stdout=stdout), organization_id=ORG, engagement_id="e1")
    assert len(obs) == 1
    assert obs[0].kind is AssetKind.SERVICE
    assert obs[0].key == "203.0.113.5:443/tcp"
    assert obs[0].attributes["tls"] is True


def test_naabu_tolerates_plain_host_port_lines():
    obs = NaabuTool().parse(
        CommandResult(["naabu"], 0, stdout="api.acme.com:8443\n"),
        organization_id=ORG,
        engagement_id="e1",
    )
    assert obs[0].key == "api.acme.com:8443/tcp"


def test_subfinder_builds_json_command_and_parses_hosts():
    tool = SubfinderTool(all_sources=True)
    inv = tool.build_invocation(["acme.com", "example.org"])
    assert inv.argv[0] == "subfinder"
    assert "-oJ" in inv.argv and "-cs" in inv.argv and "-all" in inv.argv
    assert "acme.com,example.org" in inv.argv

    stdout = (
        '{"host":"api.acme.com","sources":["crtsh","alienvault"]}\n'
        "vpn.acme.com\n"
        "garbage with spaces is still skipped by canonicalization later\n"
    )
    obs = tool.parse(CommandResult(["subfinder"], 0, stdout=stdout), organization_id=ORG, engagement_id="e1")
    assert {o.key for o in obs} >= {"api.acme.com", "vpn.acme.com"}
    assert next(o for o in obs if o.key == "api.acme.com").attributes["sources"] == [
        "crtsh",
        "alienvault",
    ]
