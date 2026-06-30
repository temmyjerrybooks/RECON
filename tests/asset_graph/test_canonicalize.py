"""Canonicalization: same real asset in different shapes -> one stable key."""
import pytest

from asset_graph import AssetKind, canonicalize
from common.errors import CanonicalizationError


def test_host_shapes_collapse_to_one_key():
    variants = [
        "API.Acme.com",
        "api.acme.com.",
        "https://api.acme.com/login?x=1",
        "  api.acme.com:8443  ",
        "http://API.ACME.COM",
    ]
    keys = {canonicalize(AssetKind.SUBDOMAIN, v) for v in variants}
    assert keys == {"api.acme.com"}


def test_ip_normalizes_ipv6():
    assert canonicalize(AssetKind.IP, "2001:0db8:0000::1") == "2001:db8::1"
    assert canonicalize(AssetKind.IP, "203.0.113.5") == "203.0.113.5"


def test_cidr_normalizes_network():
    assert canonicalize(AssetKind.CIDR, "203.0.113.7/24") == "203.0.113.0/24"


def test_port_host_and_ipv6():
    assert canonicalize(AssetKind.PORT, "API.acme.com:443") == "api.acme.com:443"
    assert canonicalize(AssetKind.PORT, "[2001:db8::1]:8080") == "2001:db8::1:8080"


def test_service_appends_proto():
    assert canonicalize(AssetKind.SERVICE, "10.0.0.1:22/SSH") == "10.0.0.1:22/ssh"
    assert canonicalize(AssetKind.SERVICE, "10.0.0.1:22") == "10.0.0.1:22"


def test_endpoint_strips_default_port_and_bare_path():
    a = canonicalize(AssetKind.ENDPOINT, "https://API.acme.com:443/")
    b = canonicalize(AssetKind.ENDPOINT, "https://api.acme.com")
    assert a == b == "https://api.acme.com"
    # non-default port is kept; query preserved; fragment dropped
    assert (
        canonicalize(AssetKind.ENDPOINT, "https://api.acme.com:8443/p?q=1#frag")
        == "https://api.acme.com:8443/p?q=1"
    )


def test_certificate_fingerprint_normalized():
    assert (
        canonicalize(AssetKind.CERTIFICATE, "AB:CD:ef:12")
        == canonicalize(AssetKind.CERTIFICATE, "0xabcdef12")
        == "abcdef12"
    )


def test_technology_name_and_version():
    assert canonicalize(AssetKind.TECHNOLOGY, "Nginx 1.25.3") == "nginx@1.25.3"
    assert canonicalize(AssetKind.TECHNOLOGY, "jQuery") == "jquery"


@pytest.mark.parametrize(
    "kind,bad",
    [
        (AssetKind.IP, "999.999.999.999"),
        (AssetKind.CIDR, "not-a-cidr"),
        (AssetKind.PORT, "host-no-port"),
        (AssetKind.PORT, "host:70000"),
        (AssetKind.CERTIFICATE, "zz:zz"),
        (AssetKind.SUBDOMAIN, "   "),
        (AssetKind.TECHNOLOGY, ""),
    ],
)
def test_bad_inputs_raise(kind, bad):
    with pytest.raises(CanonicalizationError):
        canonicalize(kind, bad)
