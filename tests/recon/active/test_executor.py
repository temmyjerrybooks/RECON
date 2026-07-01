"""FixtureExecutor records invocations (argv AND stdin) and returns canned output."""
from recon.active import CommandResult, FixtureExecutor, SubprocessExecutor


async def test_records_argv_and_stdin_and_returns_canned_stdout():
    ex = FixtureExecutor(lambda argv, stdin: "out-for:" + (stdin or ""))
    res = await ex.run(["dnsx", "-json"], stdin="api.acme.com\n")
    assert res.stdout == "out-for:api.acme.com\n"
    assert res.returncode == 0
    assert ex.calls[0].argv == ["dnsx", "-json"]
    assert ex.calls[0].stdin == "api.acme.com\n"


async def test_contacted_scans_both_argv_and_stdin():
    ex = FixtureExecutor()
    await ex.run(["nmap", "203.0.113.5"], stdin=None)  # target in argv
    await ex.run(["dnsx"], stdin="api.acme.com\n")  # target in stdin
    assert ex.contacted("203.0.113.5")
    assert ex.contacted("api.acme.com")
    assert not ex.contacted("vpn.acme.com")


async def test_responder_may_return_full_command_result():
    ex = FixtureExecutor(lambda argv, stdin: CommandResult(argv, returncode=2, stdout="", stderr="boom"))
    res = await ex.run(["x"])
    assert res.returncode == 2 and not res.ok and res.stderr == "boom"


async def test_subprocess_executor_missing_binary_fails_closed():
    ex = SubprocessExecutor()
    res = await ex.run(["definitely-not-a-real-recon-tool-xyz"])
    assert res.returncode == 127
    assert not res.ok
    assert "tool not found" in res.stderr
