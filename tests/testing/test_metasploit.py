"""Metasploit check-mode module wrapper."""
import pytest

from recon.active.executor import CommandResult
from testing import Capability, Severity, TestIntensity, TestTarget
from testing.modules import metasploit_check


def test_metasploit_check_is_roe_gated_exploitation_and_single_target():
    mod = metasploit_check(module_name="auxiliary/scanner/http/title")
    assert mod.spec.intensity is TestIntensity.INTRUSIVE
    assert Capability.EXPLOITATION in mod.spec.capabilities
    assert mod.spec.batch_size == 1


def test_metasploit_check_invocation_uses_check_not_run():
    mod = metasploit_check(
        module_name="exploit/multi/http/example_check",
        options={"RPORT": "443", "SSL": "true"},
    )
    inv = mod.build_invocation([TestTarget("203.0.113.5")])
    cmd = inv.argv[-1]
    assert inv.argv[:2] == ["msfconsole", "-q"]
    assert "check" in cmd
    assert " run" not in cmd and "exploit -j" not in cmd
    assert "setg RHOSTS 203.0.113.5" in cmd


def test_metasploit_refuses_command_injection_tokens():
    with pytest.raises(ValueError):
        metasploit_check(module_name="exploit/multi/http/good; run")
    with pytest.raises(ValueError):
        metasploit_check(module_name="exploit/multi/http/good", options={"RPORT": "443;run"})


def test_metasploit_parse_confirmed_check():
    stdout = "[+] The target appears to be vulnerable.\n"
    cands = metasploit_check(module_name="auxiliary/scanner/http/title", severity=Severity.MEDIUM).parse(
        CommandResult(["msfconsole"], 0, stdout=stdout),
        [TestTarget("203.0.113.5")],
    )
    assert len(cands) == 1
    assert cands[0].severity is Severity.MEDIUM
    assert cands[0].confirmed is True
