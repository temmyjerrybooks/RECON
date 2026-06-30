"""Restore + verify — the other half of a real backup. A dump you've never
restored is a hope, not a backup, so this path is exercised by the test suite.

Flow: load the manifest from object storage → download each artifact → verify its
sha256 against the manifest (integrity) → pg_restore the full DB dump into a target
database. A checksum mismatch fails LOUD (RestoreError) — a corrupted/truncated
offsite copy must never silently "restore".
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from typing import Optional

from .backup import BackupManifest
from .objectstore import ObjectStore

logger = logging.getLogger("recon.audit.restore")


class RestoreError(RuntimeError):
    """Restore failed — checksum mismatch, missing artifact, or pg_restore error."""


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def load_manifest(store: ObjectStore, manifest_key: str) -> BackupManifest:
    return BackupManifest.from_json(await store.get_object(manifest_key))


async def download_and_verify(store: ObjectStore, manifest: BackupManifest) -> dict[str, bytes]:
    """Download every artifact and verify its sha256 against the manifest. Raises
    RestoreError on any mismatch or missing object."""
    out: dict[str, bytes] = {}
    for art in manifest.artifacts:
        data = await store.get_object(art.key)
        got = _sha256_hex(data)
        if got != art.sha256:
            raise RestoreError(
                f"checksum mismatch for {art.name} ({art.key}): "
                f"manifest={art.sha256[:12]}… got={got[:12]}…"
            )
        if len(data) != art.size:
            raise RestoreError(f"size mismatch for {art.name}: manifest={art.size} got={len(data)}")
        out[art.name] = data
    logger.info("verified %d artifact(s) for run_id=%s", len(out), manifest.run_id)
    return out


async def restore_database(pg_restore_argv: list[str], target_database_url: str, dump: bytes) -> None:
    """pg_restore a custom-format dump (from stdin) into the target database."""
    argv = [*pg_restore_argv, "--no-owner", "--no-privileges", "-d", target_database_url]
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate(input=dump)
    if proc.returncode != 0:
        raise RestoreError(f"pg_restore failed (rc={proc.returncode}): {err.decode(errors='replace')[:500]}")


async def verify_and_restore(
    store: ObjectStore,
    manifest_key: str,
    *,
    pg_restore_argv: list[str],
    target_database_url: str,
    artifact: str = "database.dump",
) -> BackupManifest:
    """End-to-end: load manifest → download + verify all artifacts → restore the
    full-DB dump into the target. Returns the manifest that was restored."""
    manifest = await load_manifest(store, manifest_key)
    blobs = await download_and_verify(store, manifest)
    dump = blobs.get(artifact)
    if dump is None:
        raise RestoreError(f"artifact {artifact!r} not in manifest for run_id={manifest.run_id}")
    await restore_database(pg_restore_argv, target_database_url, dump)
    logger.info("restored run_id=%s artifact=%s into target", manifest.run_id, artifact)
    return manifest
