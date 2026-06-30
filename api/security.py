"""Authentication primitives: split bearer tokens + constant-time verification.

Token format:  ``<token_id>.<secret>``
  * token_id — a public, indexed lookup handle (NOT secret).
  * secret   — the high-entropy secret; only its sha256 is ever stored.

Authentication looks the principal up by ``token_id`` (so the secret is never
used as a lookup key / timing oracle), then compares the presented secret's hash
against the stored hash with ``hmac.compare_digest`` — a CONSTANT-TIME compare,
so a wrong secret can't be recovered by timing the response. Raw secrets are
never persisted (§1.C — client credentials are crown jewels).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from typing import NamedTuple, Optional


# --- Password hashing (KDF) ---------------------------------------------------
# A strong, memory-hard KDF. We use scrypt from the standard library: it is a
# genuinely strong, memory-hard password KDF (the same intent as argon2/bcrypt),
# needs NO third-party dependency (so dev, CI and prod hash identically with no
# install step), and is swappable — to move to argon2id later, change only the two
# functions below; the stored string is self-describing (algo + params + salt).
# Stored format:  scrypt$<n>$<r>$<p>$<b64 salt>$<b64 hash>
_SCRYPT_N = 1 << 15          # CPU/memory cost (32768)
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_MAXMEM = 96 * 1024 * 1024  # headroom over 128*r*N (≈32 MiB) per hash


def hash_password(password: str) -> str:
    """Hash a plaintext password with scrypt. Never store/log the plaintext."""
    if not password:
        raise ValueError("password must not be empty")
    salt = os.urandom(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"), salt=salt,
        n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_SCRYPT_DKLEN, maxmem=_SCRYPT_MAXMEM,
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N, _SCRYPT_R, _SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(dk).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check that `password` matches the stored scrypt hash. Any
    malformed input returns False (fail closed), never raises."""
    try:
        algo, n, r, p, salt_b64, hash_b64 = stored.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        dk = hashlib.scrypt(
            password.encode("utf-8"), salt=salt,
            n=int(n), r=int(r), p=int(p), dklen=len(expected), maxmem=_SCRYPT_MAXMEM,
        )
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


# --- Session + CSRF tokens ----------------------------------------------------
def new_session_token() -> str:
    """A high-entropy session token. The raw value is the cookie; only its sha256
    is stored server-side (sessions.token_sha256)."""
    return secrets.token_urlsafe(32)  # 256 bits


def hash_session_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_csrf_token() -> str:
    """Synchronizer CSRF token bound to a session; required on state-changing
    requests via the X-CSRF-Token header."""
    return secrets.token_urlsafe(24)


def hash_secret(secret: str) -> str:
    """sha256 hex of a token secret. Stored in app_users.secret_sha256."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def verify_secret(presented_secret: str, stored_secret_sha256: str) -> bool:
    """Constant-time check that `presented_secret` hashes to the stored value."""
    return hmac.compare_digest(hash_secret(presented_secret), stored_secret_sha256)


class IssuedToken(NamedTuple):
    token: str  # the full "<id>.<secret>" string handed to the client (shown once)
    token_id: str
    secret_sha256: str


def generate_token() -> IssuedToken:
    """Mint a new bearer token. Persist token_id + secret_sha256; return the full
    token to the caller exactly once."""
    token_id = secrets.token_hex(8)  # 64-bit public handle
    secret = secrets.token_urlsafe(32)  # 256-bit secret
    return IssuedToken(
        token=f"{token_id}.{secret}",
        token_id=token_id,
        secret_sha256=hash_secret(secret),
    )


def split_token(raw: str) -> Optional[tuple[str, str]]:
    """Parse a presented token into (token_id, secret). None if malformed."""
    if not raw or "." not in raw:
        return None
    token_id, _, secret = raw.partition(".")
    if not token_id or not secret:
        return None
    return token_id, secret


@dataclass(frozen=True)
class Principal:
    """The authenticated identity behind a request."""

    user_id: str
    display_name: str
    role: str  # 'operator' | 'client'
    organization_id: str
    engagement_id: Optional[str]

    @property
    def is_operator(self) -> bool:
        return self.role == "operator"
