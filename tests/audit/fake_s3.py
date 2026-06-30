"""In-process S3-compatible mock — an httpx transport that speaks enough of the S3
REST API to exercise the REAL S3ObjectStore client (SigV4-signed PUT/GET/HEAD/
DELETE, path-style) with NO network or cloud dependency.

It faithfully models S3 Object Lock in COMPLIANCE mode: an object with a
retain-until date in the future cannot be overwritten or deleted — the request is
refused with 403, exactly as a WORM bucket would. That is what the backup test
relies on to prove a shipped audit copy is undeletable for its retention window.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

import httpx


@dataclass
class _Obj:
    data: bytes
    mode: Optional[str]
    retain_until: Optional[_dt.datetime]
    content_type: str


def _now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def _err(status: int, code: str) -> httpx.Response:
    body = f"<?xml version='1.0'?><Error><Code>{code}</Code></Error>"
    return httpx.Response(status, text=body, headers={"content-type": "application/xml"})


class FakeS3:
    """A tiny WORM-aware S3 store backing an httpx.MockTransport handler.

    Object key = the request path with the leading '/<bucket>/' stripped, so it
    matches what S3ObjectStore uploads. `clock` is injectable for retention tests.
    """

    def __init__(self, bucket: str, *, clock=_now) -> None:
        self.bucket = bucket
        self.objects: dict[str, _Obj] = {}
        self._clock = clock

    # --- helpers -------------------------------------------------------------
    def _key(self, path: str) -> str:
        p = path.lstrip("/")
        prefix = self.bucket + "/"
        return p[len(prefix):] if p.startswith(prefix) else p

    def _locked(self, obj: _Obj) -> bool:
        return (
            obj.mode == "COMPLIANCE"
            and obj.retain_until is not None
            and obj.retain_until > self._clock()
        )

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport(), base_url="http://fake-s3")

    # --- the S3 REST surface we use -----------------------------------------
    def handle(self, request: httpx.Request) -> httpx.Response:
        method = request.method.upper()
        key = self._key(urlsplit(str(request.url)).path)

        if method == "PUT":
            existing = self.objects.get(key)
            if existing is not None and self._locked(existing):
                # WORM: cannot overwrite a locked object until it expires.
                return _err(403, "AccessDenied")
            mode = request.headers.get("x-amz-object-lock-mode")
            retain_hdr = request.headers.get("x-amz-object-lock-retain-until-date")
            retain = (
                _dt.datetime.strptime(retain_hdr, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc)
                if retain_hdr
                else None
            )
            data = request.content
            self.objects[key] = _Obj(
                data=data, mode=mode, retain_until=retain,
                content_type=request.headers.get("content-type", "application/octet-stream"),
            )
            etag = '"' + hashlib.md5(data).hexdigest() + '"'  # noqa: S324 (S3 ETag is md5)
            return httpx.Response(200, headers={"etag": etag})

        if method in ("GET", "HEAD"):
            obj = self.objects.get(key)
            if obj is None:
                return _err(404, "NoSuchKey")
            headers = {
                "etag": '"' + hashlib.md5(obj.data).hexdigest() + '"',  # noqa: S324
                "content-type": obj.content_type,
            }
            if obj.mode:
                headers["x-amz-object-lock-mode"] = obj.mode
            if obj.retain_until:
                headers["x-amz-object-lock-retain-until-date"] = obj.retain_until.strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                )
            return httpx.Response(200, content=(b"" if method == "HEAD" else obj.data), headers=headers)

        if method == "DELETE":
            obj = self.objects.get(key)
            if obj is not None and self._locked(obj):
                return _err(403, "AccessDenied")  # WORM: undeletable until expiry
            self.objects.pop(key, None)
            return httpx.Response(204)

        return _err(405, "MethodNotAllowed")
