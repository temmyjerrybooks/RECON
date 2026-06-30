"""Target matching.

Decides whether a concrete observed target (a hostname, URL, or IP) matches a
scope pattern under a given match kind. This mirrors the SQL target_matches()
function so the application layer and the database agree.

Hard rule: ANY malformed input, bad pattern, or unexpected error returns False
(fail closed). A scope check must never accidentally ALLOW because of a parse bug.
"""
from __future__ import annotations

import fnmatch
import ipaddress
import re
from urllib.parse import urlparse

from .models import MatchKind


# A bare hostname/IP literal: letters, digits, dot, hyphen, underscore (DNS uses
# `_` in labels like _dmarc). Anything else (`@ # / : ?`, whitespace, control
# chars) means the string is NOT a clean host, so a suffix match must fail closed —
# this is what stops `evil.com#api.acme.com` from sneaking the in-scope suffix in.
_HOSTNAME_RE = re.compile(r"[a-z0-9._-]+")


def hostname_of(target: str) -> str:
    """Extract a bare, normalized hostname from a hostname / URL / host:port string."""
    t = (target or "").strip().lower().rstrip(".")
    if "://" in t:
        host = urlparse(t).hostname
        if host:
            return host.rstrip(".")
        t = t.split("://", 1)[1]
    # strip path / query / fragment — even without a scheme, so a crafted
    # "evil.com#api.acme.com" / "evil.com?x=api.acme.com" reduces to "evil.com".
    for sep in ("/", "?", "#"):
        t = t.split(sep, 1)[0]
    # strip a port if present and this isn't a bare IPv6 literal
    if t.count(":") == 1:
        t = t.split(":", 1)[0]
    return t


def _ip(value: str) -> ipaddress._BaseAddress:
    return ipaddress.ip_address(value.strip())


def matches(pattern: str, kind: MatchKind, target: str, *, anchored: bool = False) -> bool:
    """Return True iff `target` matches `pattern` under `kind`. Fails closed.

    `anchored` controls the loose matchers (REGEX, URL_GLOB) on the INCLUDE path.
    Inclusions must be STRICT — an unanchored regex inclusion like `acme\\.com` would
    otherwise also authorize `notacme.com` / `acme.com.evil.net`, silently widening
    scope (the dangerous direction). Exclusions stay loose (anchored=False): an
    over-broad exclusion only ever DENIES more, which fails safe. The enforcement
    layer passes anchored=True for includes, anchored=False for excludes.
    """
    try:
        if kind is MatchKind.EXACT:
            return target.strip().lower() == pattern.strip().lower()

        if kind is MatchKind.DOMAIN_SUFFIX:
            host = hostname_of(target)
            pat = pattern.strip().lower().rstrip(".")
            # allow patterns written as "*.example.com" or "example.com"
            pat = pat[2:] if pat.startswith("*.") else pat
            if not host or not pat:
                return False
            # Defense in depth: only match when the extracted host is a syntactically
            # clean hostname. Junk (whitespace/control/`@#`) can't ride a suffix in.
            if not _HOSTNAME_RE.fullmatch(host):
                return False
            return host == pat or host.endswith("." + pat)

        if kind is MatchKind.IP_ADDRESS:
            return _ip(hostname_of(target)) == _ip(pattern)

        if kind is MatchKind.CIDR:
            net = ipaddress.ip_network(pattern.strip(), strict=False)
            return _ip(hostname_of(target)) in net

        if kind is MatchKind.URL_GLOB:
            # fnmatch is already whole-string; on the include path we additionally
            # forbid a glob `*` from crossing a path separator, so `https://*.acme.com/*`
            # cannot match `https://evil.com/.acme.com/x`.
            t, p = target.strip().lower(), pattern.strip().lower()
            if anchored:
                return _glob_no_slash_cross(p, t)
            return fnmatch.fnmatch(t, p)

        if kind is MatchKind.REGEX:
            # INCLUDE => fullmatch (anchored), so the pattern must describe the WHOLE
            # target, not merely occur within it. EXCLUDE => search (loose, safe).
            if anchored:
                return re.fullmatch(pattern, target) is not None
            return re.search(pattern, target) is not None

        return False  # unknown kind -> deny
    except Exception:
        # malformed IP/CIDR/regex, bad cast, anything at all -> deny
        return False


def _glob_no_slash_cross(pattern: str, target: str) -> bool:
    """fnmatch, but a `*` (and `?`) may not match across a '/' — so a single glob
    star can't jump host/path boundaries on the strict include path."""
    # fnmatch.translate emits `.*` for `*`; restrict it to non-slash so a single
    # star can't consume a '/' and jump host/path boundaries.
    regex = fnmatch.translate(pattern).replace(".*", "[^/]*")
    return re.fullmatch(regex, target) is not None
