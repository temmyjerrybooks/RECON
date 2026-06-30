"""Token auth primitives (pure — runs without DB/FastAPI)."""
from api.security import (
    generate_token,
    hash_secret,
    split_token,
    verify_secret,
)


def test_generate_token_roundtrips_and_hides_secret():
    issued = generate_token()
    token_id, secret = split_token(issued.token)  # type: ignore[misc]
    assert token_id == issued.token_id
    # the stored value is a hash, never the raw secret
    assert issued.secret_sha256 != secret
    assert issued.secret_sha256 == hash_secret(secret)


def test_verify_secret_accepts_correct_rejects_wrong():
    issued = generate_token()
    _, secret = split_token(issued.token)  # type: ignore[misc]
    assert verify_secret(secret, issued.secret_sha256) is True
    assert verify_secret(secret + "x", issued.secret_sha256) is False
    assert verify_secret("", issued.secret_sha256) is False


def test_split_token_rejects_malformed():
    assert split_token("noseparator") is None
    assert split_token(".onlysecret") is None
    assert split_token("onlyid.") is None
    assert split_token("") is None
    assert split_token("id.secret") == ("id", "secret")


def test_tokens_are_unique():
    assert generate_token().token != generate_token().token
