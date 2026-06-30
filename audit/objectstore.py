"""Object storage for offsite backups — S3-compatible (Cloudflare R2 / Backblaze
B2), with AWS Signature V4 signing and S3 Object Lock (WORM).

Why hand-rolled SigV4 instead of boto3: it keeps the dependency surface to httpx +
stdlib (no boto3), and the signer is verified against AWS's published SigV4 test
vectors (see tests/audit/test_sigv4.py) so it is correct against real R2/B2.

Object Lock: put_object sets `x-amz-object-lock-mode: COMPLIANCE` and a
`x-amz-object-lock-retain-until-date`. In COMPLIANCE mode the object cannot be
overwritten or deleted until that date — not even by the account root. That is the
whole point: a shipped audit copy an operator can delete isn't evidence. The
shipping credential should additionally be provisioned write/PUT-only.

The HTTP client is injectable (an httpx.AsyncClient), so tests drive the REAL
client against an in-process S3-protocol mock with NO network/cloud dependency.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional
from urllib.parse import urlsplit

if TYPE_CHECKING:  # pragma: no cover
    import httpx

_UNRESERVED = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"
)
_ALGORITHM = "AWS4-HMAC-SHA256"


def _uri_encode(value: str, *, keep_slash: bool) -> str:
    """AWS-style URI encoding: percent-encode everything but the unreserved set,
    optionally keeping '/' literal (for path canonicalization)."""
    out: list[str] = []
    for ch in value:
        if ch in _UNRESERVED or (ch == "/" and keep_slash):
            out.append(ch)
        else:
            out.append("".join(f"%{b:02X}" for b in ch.encode("utf-8")))
    return "".join(out)


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, datestamp: str, region: str, service: str) -> bytes:
    k_date = _hmac(("AWS4" + secret).encode("utf-8"), datestamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    return _hmac(k_service, "aws4_request")


def sign_v4(
    *,
    method: str,
    url: str,
    region: str,
    service: str,
    access_key: str,
    secret_key: str,
    payload: bytes,
    headers: dict[str, str],
    now: _dt.datetime,
) -> dict[str, str]:
    """Compute SigV4 and return the full set of headers to send (the given headers
    plus Authorization, x-amz-date, x-amz-content-sha256). `now` must be UTC."""
    parts = urlsplit(url)
    host = parts.netloc
    canonical_uri = _uri_encode(parts.path or "/", keep_slash=True)
    # Canonical query string: sorted by key, each key/value URI-encoded.
    if parts.query:
        pairs = []
        for kv in parts.query.split("&"):
            k, _, v = kv.partition("=")
            pairs.append((_uri_encode(k, keep_slash=False), _uri_encode(v, keep_slash=False)))
        canonical_qs = "&".join(f"{k}={v}" for k, v in sorted(pairs))
    else:
        canonical_qs = ""

    amzdate = now.strftime("%Y%m%dT%H%M%SZ")
    datestamp = now.strftime("%Y%m%d")
    payload_hash = _sha256_hex(payload)

    # host + x-amz-date are always signed. x-amz-content-sha256 is S3-specific and
    # is added by the caller (S3ObjectStore) when talking to S3 — so this signer can
    # be verified against the generic aws4_testsuite vectors too.
    h = {k.lower(): str(v).strip() for k, v in headers.items()}
    h["host"] = host
    h["x-amz-date"] = amzdate

    signed_names = sorted(h.keys())
    canonical_headers = "".join(f"{n}:{h[n]}\n" for n in signed_names)
    signed_headers = ";".join(signed_names)

    canonical_request = "\n".join(
        [method.upper(), canonical_uri, canonical_qs, canonical_headers, signed_headers, payload_hash]
    )
    scope = f"{datestamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [_ALGORITHM, amzdate, scope, _sha256_hex(canonical_request.encode("utf-8"))]
    )
    signature = hmac.new(
        _signing_key(secret_key, datestamp, region, service),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    authorization = (
        f"{_ALGORITHM} Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    out = dict(headers)
    out["Authorization"] = authorization
    out["x-amz-date"] = amzdate
    out["x-amz-content-sha256"] = payload_hash
    return out


@dataclass(frozen=True)
class S3Config:
    endpoint: str          # https://<acct>.r2.cloudflarestorage.com
    region: str
    bucket: str
    access_key_id: str
    secret_access_key: str

    @property
    def is_configured(self) -> bool:
        return bool(self.endpoint and self.bucket and self.access_key_id and self.secret_access_key)


class ObjectStoreError(RuntimeError):
    """A storage operation failed (non-2xx, or denied by Object Lock)."""


@dataclass(frozen=True)
class StoredObject:
    key: str
    etag: Optional[str]
    retain_until: Optional[_dt.datetime]


class ObjectStore(ABC):
    @abstractmethod
    async def put_object(
        self, key: str, data: bytes, *, lock_until: Optional[_dt.datetime] = None,
        content_type: str = "application/octet-stream",
    ) -> StoredObject: ...

    @abstractmethod
    async def get_object(self, key: str) -> bytes: ...

    @abstractmethod
    async def head_object(self, key: str) -> StoredObject: ...


class S3ObjectStore(ObjectStore):
    """S3-compatible store using SigV4 over an injectable httpx.AsyncClient.

    Path-style addressing (`{endpoint}/{bucket}/{key}`) — supported by R2, B2, and
    MinIO. The client is injected so tests can point it at an in-process mock.
    """

    def __init__(self, config: S3Config, client: "httpx.AsyncClient", *, clock=None) -> None:
        self._cfg = config
        self._client = client
        self._host = urlsplit(config.endpoint).netloc
        self._clock = clock or (lambda: _dt.datetime.now(_dt.timezone.utc))

    def _url(self, key: str) -> str:
        base = self._cfg.endpoint.rstrip("/")
        return f"{base}/{self._cfg.bucket}/{key.lstrip('/')}"

    def _signed_headers(self, method: str, url: str, payload: bytes, extra: dict[str, str]) -> dict[str, str]:
        # S3 requires x-amz-content-sha256 to be present AND signed.
        signed = dict(extra)
        signed["x-amz-content-sha256"] = _sha256_hex(payload)
        return sign_v4(
            method=method,
            url=url,
            region=self._cfg.region,
            service="s3",
            access_key=self._cfg.access_key_id,
            secret_key=self._cfg.secret_access_key,
            payload=payload,
            headers=signed,
            now=self._clock(),
        )

    async def put_object(
        self, key: str, data: bytes, *, lock_until: Optional[_dt.datetime] = None,
        content_type: str = "application/octet-stream",
    ) -> StoredObject:
        url = self._url(key)
        extra: dict[str, str] = {"content-type": content_type}
        if lock_until is not None:
            # S3 Object Lock — COMPLIANCE: write-once, undeletable until the date,
            # even by root. ISO-8601 UTC with a trailing Z.
            retain = lock_until.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            extra["x-amz-object-lock-mode"] = "COMPLIANCE"
            extra["x-amz-object-lock-retain-until-date"] = retain
        headers = self._signed_headers("PUT", url, data, extra)
        resp = await self._client.put(url, content=data, headers=headers)
        if resp.status_code not in (200, 201):
            raise ObjectStoreError(f"PUT {key} -> {resp.status_code}: {resp.text[:300]}")
        return StoredObject(key=key, etag=resp.headers.get("etag"), retain_until=lock_until)

    async def get_object(self, key: str) -> bytes:
        url = self._url(key)
        headers = self._signed_headers("GET", url, b"", {})
        resp = await self._client.get(url, headers=headers)
        if resp.status_code != 200:
            raise ObjectStoreError(f"GET {key} -> {resp.status_code}: {resp.text[:300]}")
        return resp.content

    async def head_object(self, key: str) -> StoredObject:
        url = self._url(key)
        headers = self._signed_headers("HEAD", url, b"", {})
        resp = await self._client.head(url, headers=headers)
        if resp.status_code != 200:
            raise ObjectStoreError(f"HEAD {key} -> {resp.status_code}")
        retain = resp.headers.get("x-amz-object-lock-retain-until-date")
        ru = None
        if retain:
            ru = _dt.datetime.strptime(retain, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc)
        return StoredObject(key=key, etag=resp.headers.get("etag"), retain_until=ru)
