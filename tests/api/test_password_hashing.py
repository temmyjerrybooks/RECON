"""Password KDF — pure unit tests (no DB). Proves passwords are hashed (never
plaintext), salted/unique, verifiable, and fail closed on garbage."""
from __future__ import annotations

from api.security import hash_password, verify_password

_PW = "correct horse battery staple"


def test_hash_is_not_plaintext_and_verifies():
    h = hash_password(_PW)
    assert h.startswith("scrypt$")
    assert _PW not in h  # plaintext never embedded
    assert verify_password(_PW, h) is True
    assert verify_password("wrong password", h) is False


def test_hashes_are_salted_and_unique():
    # Same password hashed twice -> different strings (random per-hash salt).
    assert hash_password(_PW) != hash_password(_PW)


def test_verify_fails_closed_on_malformed_input():
    assert verify_password("x", "not-a-valid-hash") is False
    assert verify_password("x", "") is False
    assert verify_password("x", "scrypt$bad$params") is False


def test_empty_password_rejected_at_hash_time():
    import pytest

    with pytest.raises(ValueError):
        hash_password("")
