"""Remediation guidance — original, concise, per finding type.

Copyright discipline (§8): every entry is the platform's OWN short guidance plus a
SINGLE reference link per source — we never paste large copyrighted external blocks
(no copied CVE writeups / cheat-sheet text). A test enforces the length cap and the
one-reference rule.

`remediation_for` classifies a finding by its title/evidence (deterministic, most-
specific-first) and returns the matching guidance, falling back to generic advice.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Remediation:
    category: str
    guidance: str  # original, concise (≤ ~700 chars)
    reference: str  # exactly one reference URL per source


_GENERIC = Remediation(
    category="generic",
    guidance=(
        "Patch the affected component to a fixed version per the vendor's advisory, "
        "remove the exposure if the component is unnecessary, and re-test to confirm "
        "closure. Apply least privilege and network segmentation around the asset."
    ),
    reference="https://owasp.org/www-project-top-ten/",
)

_KB: dict[str, Remediation] = {
    "sqli": Remediation(
        "sqli",
        "Use parameterized queries / prepared statements for every database call; "
        "never assemble SQL by string concatenation. Validate input server-side and "
        "run the application under a least-privilege database account.",
        "https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html",
    ),
    "path_traversal": Remediation(
        "path_traversal",
        "Canonicalize requested paths and confirm they resolve within an allowlisted "
        "base directory; reject '..' sequences and absolute paths. Prefer an indirection "
        "map (id -> file) over serving user-supplied paths directly.",
        "https://owasp.org/www-community/attacks/Path_Traversal",
    ),
    "rce": Remediation(
        "rce",
        "Treat as a containment incident: patch or remove the affected component "
        "immediately, rotate any credentials reachable from the host, and restrict "
        "inbound/outbound network from it until verified clean.",
        "https://owasp.org/www-community/attacks/Code_Injection",
    ),
    "xss": Remediation(
        "xss",
        "Context-encode all output, enable a strict Content-Security-Policy, and rely "
        "on framework auto-escaping. Validate and sanitize input on the server.",
        "https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html",
    ),
    "exposed_auth": Remediation(
        "exposed_auth",
        "Restrict admin/login interfaces to a VPN or IP allowlist, enforce MFA and "
        "strict rate-limiting, and confirm no default or weak credentials remain.",
        "https://owasp.org/www-project-application-security-verification-standard/",
    ),
    "weak_tls": Remediation(
        "weak_tls",
        "Disable TLS 1.0/1.1 and weak ciphers; require TLS 1.2+ (prefer 1.3) with "
        "modern cipher suites, and enable HSTS on web endpoints.",
        "https://wiki.mozilla.org/Security/Server_Side_TLS",
    ),
    "info_disclosure": Remediation(
        "info_disclosure",
        "Suppress version banners and verbose errors in production: return generic "
        "error pages and strip Server/X-Powered-By/version headers.",
        "https://owasp.org/www-project-secure-headers/",
    ),
    "default_login": Remediation(
        "default_login",
        "Change or disable all default credentials, enforce a rotation policy, and "
        "remove unused default accounts and sample applications.",
        "https://owasp.org/www-community/vulnerabilities/Use_of_hard-coded_password",
    ),
}

# (substring -> category), checked in order: most specific first.
_RULES: list[tuple[tuple[str, ...], str]] = [
    (("sql injection", "sqli", "sql-injection"), "sqli"),
    (("path traversal", "directory traversal", "lfi", "file inclusion"), "path_traversal"),
    (("remote code execution", "code execution", " rce", "rce ", "log4shell", "log4j", "deserialization"), "rce"),
    (("cross-site scripting", "cross site scripting", "xss"), "xss"),
    (("admin panel", "admin interface", "login", "sign_in", "exposed panel", "unauthenticated admin"), "exposed_auth"),
    (("tls", "ssl", "cipher", "certificate"), "weak_tls"),
    (("default credential", "default-login", "default login", "default password"), "default_login"),
    (("verbose", "version disclos", "discloses version", "server header", "banner", "information disclosure"), "info_disclosure"),
]


def classify(title: str, evidence: dict | None = None) -> str:
    hay = (title or "").lower()
    ev = evidence or {}
    extra = " ".join(str(ev.get(k, "")) for k in ("template_id", "matcher_name", "type")).lower()
    hay = f"{hay} {extra}"
    for needles, category in _RULES:
        if any(n in hay for n in needles):
            return category
    return "generic"


def remediation_for(title: str, evidence: dict | None = None) -> Remediation:
    return _KB.get(classify(title, evidence), _GENERIC)


def all_remediations() -> list[Remediation]:
    return list(_KB.values()) + [_GENERIC]
