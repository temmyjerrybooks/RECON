"""Remediation KB: classification per finding type + copyright-safety guard."""
from reporting.remediation import all_remediations, classify, remediation_for


def test_classify_common_finding_types():
    assert classify("SQL injection — authentication bypass") == "sqli"
    assert classify("GitLab path traversal -> arbitrary file write") == "path_traversal"
    assert classify("Remote code execution via Log4Shell") == "rce"
    assert classify("Reflected XSS in search") == "xss"
    assert classify("Unauthenticated admin panel access") == "exposed_auth"
    assert classify("TLS 1.0 still enabled on edge") == "weak_tls"
    assert classify("Verbose server header discloses version") == "info_disclosure"
    assert classify("Something entirely novel") == "generic"


def test_remediation_for_returns_matching_guidance():
    rem = remediation_for("SQL injection in login")
    assert rem.category == "sqli"
    assert "parameterized" in rem.guidance.lower()
    assert rem.reference.startswith("http")


def test_classify_uses_evidence_template_id():
    # title is vague but the nuclei template id reveals the class
    assert classify("Issue detected", {"template_id": "CVE-2021-44228-log4j-rce"}) == "rce"


def test_remediation_is_copyright_safe():
    # Every entry: concise (no pasted blocks) and exactly ONE reference link.
    for rem in all_remediations():
        assert len(rem.guidance) <= 700, f"{rem.category} guidance too long (looks pasted)"
        assert rem.reference.startswith("http")
        assert " http" not in rem.guidance and "http://" not in rem.guidance and "https://" not in rem.guidance, (
            f"{rem.category} guidance embeds a URL — keep one reference, in the reference field"
        )
