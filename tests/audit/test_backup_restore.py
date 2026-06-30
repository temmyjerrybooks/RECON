"""Offsite backup + restore — proven against the in-process S3 mock (no cloud).

Covers:
  * Object Lock (WORM): a locked object cannot be overwritten or deleted until it
    expires; an unlocked one can.
  * Integrity: download_and_verify accepts matching checksums and REJECTS a
    tampered artifact.
  * Failure alarms: a failed pg_dump raises BackupError AND logs an ALARM.
  * Full round-trip (needs docker + asyncpg + RECON_TEST_DATABASE_URL): run_backup
    ships a real pg_dump under Object Lock; verify_and_restore reconstructs the DB
    into a fresh database and the sentinel row is present.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import shutil
import uuid

import pytest

httpx = pytest.importorskip("httpx")

from audit.backup import BackupArtifact, BackupManifest, BackupError, run_backup  # noqa: E402
from audit.objectstore import S3Config, S3ObjectStore  # noqa: E402
from audit.restore import RestoreError, download_and_verify, verify_and_restore  # noqa: E402

from .fake_s3 import FakeS3  # noqa: E402

BUCKET = "sentinel-audit-offsite"


def _store(fake: FakeS3) -> S3ObjectStore:
    cfg = S3Config(
        endpoint="http://fake-s3",
        region="auto",
        bucket=BUCKET,
        access_key_id="AKIA_TEST",
        secret_access_key="s3-secret-should-never-be-logged",
    )
    return S3ObjectStore(cfg, fake.client())


# --- Object Lock (WORM) — no DB needed --------------------------------------


async def test_object_lock_blocks_overwrite_and_delete():
    fake = FakeS3(BUCKET)
    store = _store(fake)
    lock_until = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)

    await store.put_object("locked/a.bin", b"original", lock_until=lock_until)
    head = await store.head_object("locked/a.bin")
    assert head.retain_until is not None and head.retain_until > dt.datetime.now(dt.timezone.utc)

    # Overwrite + delete are refused while locked (raw client — S3ObjectStore has no
    # delete by design; here we prove the WORM semantics directly).
    c = fake.client()
    try:
        assert (await c.put(f"http://fake-s3/{BUCKET}/locked/a.bin", content=b"evil")).status_code == 403
        assert (await c.delete(f"http://fake-s3/{BUCKET}/locked/a.bin")).status_code == 403
    finally:
        await c.aclose()
    # The original is intact.
    assert await store.get_object("locked/a.bin") == b"original"

    # An UNLOCKED object can be deleted — proving the block is the lock, not the mock.
    await store.put_object("free/b.bin", b"x")
    c = fake.client()
    try:
        assert (await c.delete(f"http://fake-s3/{BUCKET}/free/b.bin")).status_code == 204
    finally:
        await c.aclose()


async def test_expired_lock_allows_delete():
    # An object whose retention already passed is deletable (window enforcement, not
    # permanent immutability).
    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    fake = FakeS3(BUCKET)
    store = _store(fake)
    await store.put_object("old/c.bin", b"y", lock_until=past)
    c = fake.client()
    try:
        assert (await c.delete(f"http://fake-s3/{BUCKET}/old/c.bin")).status_code == 204
    finally:
        await c.aclose()


# --- Integrity --------------------------------------------------------------


async def test_download_and_verify_detects_tampering():
    import hashlib

    fake = FakeS3(BUCKET)
    store = _store(fake)
    data = b"the audit dump bytes"
    key = "recon/run1/audit_log.dump"
    await store.put_object(key, data)
    manifest = BackupManifest(
        run_id="run1",
        created_at=dt.datetime.now(dt.timezone.utc),
        database="recon",
        retention_until=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=7),
        artifacts=[BackupArtifact(name="audit_log.dump", key=key, size=len(data), sha256=hashlib.sha256(data).hexdigest())],
    )
    # Intact -> verifies.
    blobs = await download_and_verify(store, manifest)
    assert blobs["audit_log.dump"] == data

    # Tamper the stored bytes -> verification fails loudly.
    fake.objects[key].data = b"the audit dump bytes (tampered)"
    with pytest.raises(RestoreError):
        await download_and_verify(store, manifest)


# --- Failure alarms ---------------------------------------------------------


async def test_failed_backup_raises_and_alarms(caplog):
    fake = FakeS3(BUCKET)
    store = _store(fake)
    with caplog.at_level(logging.ERROR, logger="recon.audit.backup"):
        with pytest.raises(BackupError):
            await run_backup(
                store,
                database_url="postgresql://x/y",
                pg_dump_argv=["definitely-not-a-real-binary-xyz"],
                lock_days=7,
            )
    assert any("ALARM" in r.message and "FAILED" in r.message for r in caplog.records)
    assert fake.objects == {}  # nothing shipped on failure


# --- Full round-trip (docker + asyncpg + test DB) ---------------------------

DB_URL = os.environ.get("RECON_TEST_DATABASE_URL")
_have_docker = shutil.which("docker") is not None
_roundtrip = pytest.mark.skipif(
    not (DB_URL and _have_docker), reason="needs docker + RECON_TEST_DATABASE_URL"
)


async def _run(*argv: str, stdin: bytes | None = None) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE if stdin is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate(input=stdin)
    return proc.returncode, out, err


@_roundtrip
async def test_backup_and_restore_roundtrip():
    asyncpg = pytest.importorskip("asyncpg")

    pg_dump = ["docker", "exec", "-i", "recon-pg", "pg_dump"]
    pg_restore = ["docker", "exec", "-i", "recon-pg", "pg_restore"]
    restore_db = "recon_restore_test"
    restore_url = DB_URL.rsplit("/", 1)[0] + "/" + restore_db

    sentinel = f"backup-sentinel-{uuid.uuid4()}"
    conn = await asyncpg.connect(DB_URL)
    org_id = await conn.fetchval("INSERT INTO organizations (name) VALUES ($1) RETURNING id", sentinel)
    await conn.close()

    fake = FakeS3(BUCKET)
    store = _store(fake)
    try:
        # 1) Back up the live test DB, shipped under Object Lock.
        manifest = await run_backup(
            store, database_url=DB_URL, pg_dump_argv=pg_dump, lock_days=7, prefix="test"
        )
        assert {a.name for a in manifest.artifacts} == {"database.dump", "audit_log.dump"}
        for art in manifest.artifacts:
            head = await store.head_object(art.key)
            assert head.retain_until is not None and head.retain_until > dt.datetime.now(dt.timezone.utc)

        # 2) Fresh target database.
        await _run("docker", "exec", "recon-pg", "dropdb", "-U", "postgres", "--if-exists", restore_db)
        rc, _, err = await _run("docker", "exec", "recon-pg", "createdb", "-U", "postgres", restore_db)
        assert rc == 0, err.decode()

        # 3) Verify checksums against the manifest + restore the full DB dump.
        restored = await verify_and_restore(
            store, manifest.manifest_key, pg_restore_argv=pg_restore, target_database_url=DB_URL.rsplit("/", 1)[0] + "/" + restore_db
        )
        assert restored.run_id == manifest.run_id

        # 4) The restored database contains the sentinel + the audit_log table.
        rconn = await asyncpg.connect(restore_url)
        try:
            assert await rconn.fetchval("SELECT count(*) FROM organizations WHERE name=$1", sentinel) == 1
            assert await rconn.fetchval("SELECT to_regclass('public.audit_log') IS NOT NULL") is True
        finally:
            await rconn.close()
    finally:
        # cleanup: drop the restore DB, remove the sentinel from the test DB.
        await _run("docker", "exec", "recon-pg", "dropdb", "-U", "postgres", "--if-exists", restore_db)
        conn = await asyncpg.connect(DB_URL)
        await conn.execute("DELETE FROM organizations WHERE id=$1", org_id)
        await conn.close()
