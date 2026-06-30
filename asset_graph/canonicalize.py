"""Canonicalization — stable dedup keys per asset kind.

`canonical_key` is the dedup identity within (organization_id, kind). The same
real-world asset reported by different sources, in different shapes, MUST collapse
to the same key — otherwise the asset graph fragments and dedup/diff break.

Rules are deterministic and conservative. We reuse `scope_engine.matching.hostname_of`
for hostname normalization so the asset graph and the scope gate agree on what a
host *is* (a divergence there would let an asset dodge a scope match).

Empty / unparseable identities raise `CanonicalizationError` — ingest refuses to
mint junk rows rather than guess.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit, urlunsplit

from common.errors import CanonicalizationError
from scope_engine.matching import hostname_of

from .models import AssetKind

# Default ports stripped from endpoint URLs so http://h:80/ == http://h/.
_DEFAULT_PORTS = {"http": 80, "https": 443, "ftp": 21, "ws": 80, "wss": 443}


def _require(value: str, what: str) -> str:
    v = (value or "").strip()
    if not v:
        raise CanonicalizationError(f"empty {what}")
    return v


def _canon_host(raw: str) -> str:
    """Lowercase, strip scheme/path/port/trailing-dot, IDNA-encode where possible."""
    host = hostname_of(_require(raw, "hostname"))
    if not host:
        raise CanonicalizationError(f"could not extract a hostname from {raw!r}")
    # Best-effort punycode so an IDN and its A-label collapse to one key.
    try:
        host = host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        pass  # keep the lowercased unicode form; never fail ingest over this
    return host.rstrip(".")


def _canon_ip(raw: str) -> str:
    try:
        return str(ipaddress.ip_address(_require(raw, "ip").split("/")[0]))
    except ValueError as exc:
        raise CanonicalizationError(f"invalid IP address {raw!r}") from exc


def _canon_cidr(raw: str) -> str:
    try:
        return str(ipaddress.ip_network(_require(raw, "cidr"), strict=False))
    except ValueError as exc:
        raise CanonicalizationError(f"invalid CIDR {raw!r}") from exc


def _split_host_port(raw: str) -> tuple[str, int]:
    """Parse 'host:port' / 'ip:port' (IPv6 in brackets) into (canon_host, port)."""
    s = _require(raw, "host:port")
    # IPv6 literal in brackets: [2001:db8::1]:443
    if s.startswith("["):
        host_part, _, port_part = s.partition("]:")
        host_part = host_part.lstrip("[")
    else:
        host_part, sep, port_part = s.rpartition(":")
        if not sep:  # no port present
            raise CanonicalizationError(f"missing port in {raw!r}")
    try:
        port = int(port_part)
    except ValueError as exc:
        raise CanonicalizationError(f"invalid port in {raw!r}") from exc
    if not 0 < port < 65536:
        raise CanonicalizationError(f"port out of range in {raw!r}")
    # host may be an IP or a name; normalize either way.
    try:
        host = _canon_ip(host_part)
    except CanonicalizationError:
        host = _canon_host(host_part)
    return host, port


def _canon_port(raw: str) -> str:
    host, port = _split_host_port(raw)
    return f"{host}:{port}"


def _canon_endpoint(raw: str) -> str:
    """Normalize a URL: lowercase scheme+host, strip default port, drop fragment.

    Path/query case is preserved (servers may be case-sensitive there); a bare
    '/' path normalizes away so 'https://h' == 'https://h/'.
    """
    s = _require(raw, "endpoint")
    if "://" not in s:
        s = "http://" + s
    parts = urlsplit(s)
    scheme = parts.scheme.lower()
    host = _canon_host(parts.hostname or "")
    netloc = host
    if parts.port is not None and parts.port != _DEFAULT_PORTS.get(scheme):
        netloc = f"{host}:{parts.port}"
    path = parts.path
    if path == "/":
        path = ""
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def _canon_certificate(raw: str) -> str:
    """Cert fingerprint: lowercase hex, strip ':' / whitespace / '0x' prefix."""
    s = _require(raw, "certificate fingerprint").lower().replace(":", "").replace(" ", "")
    if s.startswith("0x"):
        s = s[2:]
    if not s or any(c not in "0123456789abcdef" for c in s):
        raise CanonicalizationError(f"not a hex fingerprint: {raw!r}")
    return s


def _canon_technology(raw: str) -> str:
    """'Nginx 1.25.3' / 'nginx@1.25.3' -> 'nginx@1.25.3'; 'jQuery' -> 'jquery'."""
    s = _require(raw, "technology").lower()
    if "@" in s:
        name, _, version = s.partition("@")
    else:
        name, _, version = s.partition(" ")
    name = name.strip()
    version = version.strip()
    if not name:
        raise CanonicalizationError(f"technology has no name: {raw!r}")
    return f"{name}@{version}" if version else name


def _canon_lower(raw: str, what: str) -> str:
    return _require(raw, what).lower()


def canonicalize(kind: AssetKind, raw: str) -> str:
    """Return the stable dedup key for `raw` under `kind`. Raises on bad input."""
    if kind in (AssetKind.DOMAIN, AssetKind.SUBDOMAIN, AssetKind.HOST):
        return _canon_host(raw)
    if kind is AssetKind.IP:
        return _canon_ip(raw)
    if kind is AssetKind.CIDR:
        return _canon_cidr(raw)
    if kind is AssetKind.PORT:
        return _canon_port(raw)
    if kind is AssetKind.SERVICE:
        # 'host:port/proto' or 'host:port'; proto (if any) lowercased, appended.
        base, sep, proto = _require(raw, "service").partition("/")
        key = _canon_port(base)
        return f"{key}/{proto.strip().lower()}" if sep and proto.strip() else key
    if kind is AssetKind.ENDPOINT:
        return _canon_endpoint(raw)
    if kind is AssetKind.CERTIFICATE:
        return _canon_certificate(raw)
    if kind is AssetKind.TECHNOLOGY:
        return _canon_technology(raw)
    if kind in (AssetKind.EMAIL, AssetKind.ORGANIZATION, AssetKind.CLOUD_RESOURCE):
        return _canon_lower(raw, kind.value)
    # parameter, credential_leak_ref, and any future kind: trim, keep verbatim.
    return _require(raw, kind.value)
