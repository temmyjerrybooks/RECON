"""ffuf content discovery wrapper."""
from asset_graph import AssetKind
from recon.active import CommandResult, FixtureExecutor, FfufContentTool, GatedActiveRunner
from scope_engine import MatchKind as K

from .conftest import NOW, ORG, make_scope


def test_ffuf_is_single_target_and_appends_fuzz_marker():
    tool = FfufContentTool(wordlist_path="/tmp/words.txt", rate_per_second=20)
    assert tool.spec.batch_size == 1
    inv = tool.build_invocation(["https://api.acme.com"])
    assert inv.argv[:2] == ["ffuf", "-w"]
    assert "https://api.acme.com/FUZZ" in inv.argv
    assert "-json" in inv.argv and "-noninteractive" in inv.argv


def test_ffuf_parses_json_results_object():
    stdout = (
        '{"results":[{"url":"https://api.acme.com/admin","status":200,"length":1234,'
        '"words":12,"lines":2,"content-type":"text/html"}]}'
    )
    obs = FfufContentTool(wordlist_path="/tmp/words.txt").parse(
        CommandResult(["ffuf"], 0, stdout=stdout),
        organization_id=ORG,
        engagement_id="e1",
    )
    assert len(obs) == 1
    assert obs[0].kind is AssetKind.ENDPOINT
    assert obs[0].key == "https://api.acme.com/admin"
    assert obs[0].attributes["status_code"] == 200


async def test_ffuf_runner_chunks_allowed_targets_and_never_contacts_denied(store, audit):
    scope = make_scope([(K.DOMAIN_SUFFIX, "*.acme.com")])
    ex = FixtureExecutor(
        lambda argv, stdin: (
            '{"results":[{"url":"'
            + argv[argv.index("-u") + 1].replace("FUZZ", "admin")
            + '","status":200}]}'
        )
    )
    res = await GatedActiveRunner(scope=scope, store=store, audit=audit, executor=ex).run(
        FfufContentTool(wordlist_path="/tmp/words.txt"),
        ["api.acme.com", "vpn.acme.com", "evil.com"],
        organization_id=ORG,
        engagement_id="e1",
        now=NOW,
    )
    assert res.allowed == ["api.acme.com", "vpn.acme.com"]
    assert len(ex.calls) == 2
    assert not ex.contacted("evil.com")
    assert res.observations == 2
