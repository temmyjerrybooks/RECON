"""nuclei wrapper: invocation shape, capability gating preset, and pure parse of
JSONL output into CONFIRMED candidates with evidence."""
from recon.active.executor import CommandResult
from testing import Capability, Severity, TestIntensity, TestTarget
from testing.modules import nuclei_exploits, nuclei_exposures

_FIXTURE = (
    '{"template-id":"CVE-2024-0402","info":{"name":"GitLab Path Traversal","severity":"critical"},'
    '"type":"http","host":"203.0.113.42","matched-at":"https://203.0.113.42:8443/x",'
    '"matcher-name":"status","request":"GET /x HTTP/1.1","response":"HTTP/1.1 200 OK"}\n'
    '{"template-id":"exposed-panel","info":{"name":"Admin Panel","severity":"info"},'
    '"matched-at":"https://api.acme.com/admin"}\n'
    "garbage-not-json\n"
)


def test_exposures_preset_is_safe_no_caps():
    m = nuclei_exposures()
    assert m.spec.intensity is TestIntensity.SAFE
    assert m.spec.capabilities == frozenset()


def test_exploits_preset_requires_exploitation_capability():
    m = nuclei_exploits()
    assert m.spec.intensity is TestIntensity.INTRUSIVE
    assert Capability.EXPLOITATION in m.spec.capabilities


def test_build_invocation_puts_targets_on_stdin_with_rate_limit():
    m = nuclei_exploits(rate_per_min=120)
    inv = m.build_invocation([TestTarget("api.acme.com"), TestTarget("vpn.acme.com")])
    assert inv.argv[0] == "nuclei" and "-jsonl" in inv.argv
    assert "-rate-limit" in inv.argv and "120" in inv.argv
    assert "api.acme.com" in inv.stdin and "vpn.acme.com" in inv.stdin


def test_parse_emits_confirmed_candidates_with_evidence():
    res = CommandResult(argv=["nuclei"], returncode=0, stdout=_FIXTURE)
    cands = nuclei_exposures().parse(res, [TestTarget("203.0.113.42")])
    assert len(cands) == 2
    crit = next(c for c in cands if c.signature == "CVE-2024-0402")
    assert crit.severity is Severity.CRITICAL
    assert crit.confirmed is True  # a nuclei match IS the validation
    assert crit.evidence["matched_at"] == "https://203.0.113.42:8443/x"
    assert crit.evidence["template_id"] == "CVE-2024-0402"
    info = next(c for c in cands if c.signature == "exposed-panel")
    assert info.severity is Severity.INFO
