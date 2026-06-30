"""sqlmap module wrapper."""
from recon.active.executor import CommandResult
from testing import Capability, Severity, TestIntensity, TestTarget
from testing.modules import sqlmap_sqli


def test_sqlmap_module_is_intrusive_exploitation_single_target():
    mod = sqlmap_sqli(level=2, risk=1)
    assert mod.spec.intensity is TestIntensity.INTRUSIVE
    assert Capability.EXPLOITATION in mod.spec.capabilities
    assert mod.spec.batch_size == 1
    assert mod.applies_to(TestTarget("https://api.acme.com/search?q=1", kind="endpoint"))
    assert not mod.applies_to(TestTarget("api.acme.com", kind="subdomain"))


def test_sqlmap_invocation_is_non_destructive_confirmation():
    inv = sqlmap_sqli(output_dir="/tmp/sqlmap").build_invocation(
        [TestTarget("https://api.acme.com/search?q=1")]
    )
    assert inv.argv[:3] == ["sqlmap", "-u", "https://api.acme.com/search?q=1"]
    assert "--batch" in inv.argv and "--smart" in inv.argv
    assert "--dump" not in inv.argv and "--os-shell" not in inv.argv


def test_sqlmap_parse_confirmed_sqli():
    stdout = """
    GET parameter 'q' is vulnerable. Do you want to keep testing the others? [y/N]
    Parameter: q (GET)
    back-end DBMS: PostgreSQL
    sqlmap identified the following injection point(s)
    """
    cands = sqlmap_sqli().parse(
        CommandResult(["sqlmap"], 0, stdout=stdout),
        [TestTarget("https://api.acme.com/search?q=1")],
    )
    assert len(cands) == 1
    assert cands[0].severity is Severity.HIGH
    assert cands[0].confirmed is True
    assert cands[0].evidence["parameter"] == "q"


def test_sqlmap_parse_no_vulnerability_is_empty():
    result = CommandResult(["sqlmap"], 0, stdout="all tested parameters appear to be not injectable")
    assert sqlmap_sqli().parse(result, []) == []
