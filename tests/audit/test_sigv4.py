"""SigV4 signer — known-answer tests against AWS's published, independent vectors.

Two non-circular anchors:
  1. The signing-key derivation KAT from the AWS SigV4 docs (secret/20150830/
     us-east-1/iam -> a documented 32-byte key).
  2. The `get-vanilla` case from AWS's `aws4_testsuite` -> a documented final
     signature.

If both reproduce exactly, the signer is correct against real R2/B2/S3, with no
network. (Credentials below are AWS's public doc/test examples, not real keys.)
"""
from __future__ import annotations

import datetime as dt

from audit.objectstore import _signing_key, sign_v4

_TEST_SECRET = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"


def test_signing_key_derivation_kat():
    key = _signing_key(_TEST_SECRET, "20150830", "us-east-1", "iam").hex()
    assert key == "c4afb1cc5771d871763a393e44b703571b55cc28424d1a5e86da6ed3c154a4b9"


def test_aws4_testsuite_get_vanilla():
    out = sign_v4(
        method="GET",
        url="https://example.amazonaws.com/",
        region="us-east-1",
        service="service",
        access_key="AKIDEXAMPLE",
        secret_key=_TEST_SECRET,
        payload=b"",
        headers={},
        now=dt.datetime(2015, 8, 30, 12, 36, 0, tzinfo=dt.timezone.utc),
    )
    sig = out["Authorization"].split("Signature=", 1)[1]
    assert sig == "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"
    assert "SignedHeaders=host;x-amz-date" in out["Authorization"]
