"""Secret hygiene (§1.C / §10 item 2):
  * a backup run must never log the storage secret or the DB password;
  * secret config fields must default empty (no secret baked into the repo);
  * no AWS-key / private-key literals in the non-test source tree.
"""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("httpx")

from audit.backup import run_backup  # noqa: E402
from audit.objectstore import S3Config, S3ObjectStore  # noqa: E402

from .fake_s3 import FakeS3  # noqa: E402

_DB_PASSWORD = "SUPERSECRETPW_must_not_be_logged"
_S3_SECRET = "s3secret_must_not_be_logged"


async def test_backup_does_not_log_secrets(caplog):
    fake = FakeS3("bucket")
    store = S3ObjectStore(
        S3Config("http://fake-s3", "auto", "bucket", "AKIA_TEST", _S3_SECRET),
        fake.client(),
    )
    # A fake pg_dump that emits bytes and ignores its args — no real DB needed.
    fake_dump = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'PGDMP-fake-dump')"]
    with caplog.at_level(logging.DEBUG):
        manifest = await run_backup(
            store,
            database_url=f"postgresql://recon:{_DB_PASSWORD}@localhost:5432/recon",
            pg_dump_argv=fake_dump,
            lock_days=7,
        )
    assert manifest.artifacts  # it actually ran + shipped
    blob = "\n".join(r.getMessage() for r in caplog.records)
    assert _DB_PASSWORD not in blob
    assert _S3_SECRET not in blob


def test_secret_config_fields_default_empty(monkeypatch):
    # No RECON_BACKUP_* in env -> the secret fields are empty (nothing baked in).
    for var in (
        "RECON_BACKUP_S3_ACCESS_KEY_ID",
        "RECON_BACKUP_S3_SECRET_ACCESS_KEY",
        "RECON_BACKUP_S3_ENDPOINT",
    ):
        monkeypatch.delenv(var, raising=False)
    from common.config import Settings

    s = Settings(_env_file=None)
    assert s.backup_s3_secret_access_key == ""
    assert s.backup_s3_access_key_id == ""


def test_no_secret_literals_in_source():
    root = Path(__file__).resolve().parents[2]
    src_dirs = ["api", "audit", "common", "recon", "scope_engine", "asset_graph",
                "monitoring", "intel", "testing", "risk", "reporting", "scripts"]
    aws_key = re.compile(r"AKIA[0-9A-Z]{16}")
    private_key = re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY")
    offenders: list[str] = []
    for d in src_dirs:
        for path in (root / d).rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            if aws_key.search(text) or private_key.search(text):
                offenders.append(str(path))
    assert offenders == [], f"possible secret literal(s): {offenders}"
