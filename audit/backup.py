"""Offsite backup — nightly pg_dump + a dedicated audit_log export, checksummed,
manifested, and shipped to object storage under WORM Object Lock (§10 / §1.C).

What it produces per run (keys under `<prefix>/<run_id>/`):
  * database.dump   — full DB, pg_dump custom format (pg_restore-able)
  * audit_log.dump  — dedicated export of just the audit_log table
  * manifest.json   — run metadata + sha256 of every artifact (restore verifies it)

Every artifact (manifest included) is uploaded with an Object-Lock retain-until
date, so the shipped copy is write-once for the retention window. A failed run
ALARMS (logs an error) and raises — it never silently skips. Secrets (DSN
password, storage keys) are never logged.
"""
from __future__ import annotations

import asyncio
import dataclasses
import datetime as _dt
import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit

from .objectstore import ObjectStore

logger = logging.getLogger("recon.audit.backup")


class BackupError(RuntimeError):
    """A backup run failed. Raised after the failure is logged as an alarm."""


@dataclass(frozen=True)
class BackupArtifact:
    name: str
    key: str
    size: int
    sha256: str


@dataclass
class BackupManifest:
    run_id: str
    created_at: _dt.datetime
    database: str
    retention_until: _dt.datetime
    artifacts: list[BackupArtifact] = field(default_factory=list)
    manifest_key: Optional[str] = None

    def to_json(self) -> str:
        return json.dumps(
            {
                "run_id": self.run_id,
                "created_at": self.created_at.astimezone(_dt.timezone.utc).isoformat(),
                "database": self.database,
                "retention_until": self.retention_until.astimezone(_dt.timezone.utc).isoformat(),
                "artifacts": [dataclasses.asdict(a) for a in self.artifacts],
            },
            indent=2,
            sort_keys=True,
        )

    @staticmethod
    def from_json(raw: bytes | str) -> "BackupManifest":
        d = json.loads(raw)
        return BackupManifest(
            run_id=d["run_id"],
            created_at=_dt.datetime.fromisoformat(d["created_at"]),
            database=d["database"],
            retention_until=_dt.datetime.fromisoformat(d["retention_until"]),
            artifacts=[BackupArtifact(**a) for a in d["artifacts"]],
        )


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dbname(database_url: str) -> str:
    return (urlsplit(database_url).path or "/").lstrip("/") or "unknown"


async def _pg_dump(argv_prefix: list[str], database_url: str, *, only_table: Optional[str] = None) -> bytes:
    """Run pg_dump (custom format) and return the dump bytes from stdout. The DSN is
    the LAST arg (never logged). Raises BackupError on non-zero exit / empty output."""
    argv = [*argv_prefix, "-Fc", "--no-owner", "--no-privileges"]
    if only_table is not None:
        argv += ["-t", only_table]
    argv += [database_url]
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise BackupError(f"pg_dump failed (rc={proc.returncode}): {err.decode(errors='replace')[:400]}")
    if not out:
        raise BackupError("pg_dump produced no output")
    return out


async def run_backup(
    store: ObjectStore,
    *,
    database_url: str,
    pg_dump_argv: list[str],
    lock_days: int,
    prefix: str = "recon",
    clock=None,
) -> BackupManifest:
    """Dump → checksum → manifest → ship (Object-Lock). Returns the manifest.
    Raises BackupError (after alarming) on any failure."""
    clock = clock or (lambda: _dt.datetime.now(_dt.timezone.utc))
    started = clock()
    run_id = started.strftime("%Y%m%dT%H%M%SZ")
    retain_until = started + _dt.timedelta(days=lock_days)
    try:
        full = await _pg_dump(pg_dump_argv, database_url)
        audit = await _pg_dump(pg_dump_argv, database_url, only_table="audit_log")

        artifacts: list[BackupArtifact] = []
        for name, data in (("database.dump", full), ("audit_log.dump", audit)):
            key = f"{prefix}/{run_id}/{name}"
            artifacts.append(BackupArtifact(name=name, key=key, size=len(data), sha256=_sha256_hex(data)))
            await store.put_object(key, data, lock_until=retain_until)

        manifest = BackupManifest(
            run_id=run_id,
            created_at=started,
            database=_dbname(database_url),
            retention_until=retain_until,
            artifacts=artifacts,
        )
        manifest_key = f"{prefix}/{run_id}/manifest.json"
        await store.put_object(
            manifest_key, manifest.to_json().encode("utf-8"),
            lock_until=retain_until, content_type="application/json",
        )
        manifest.manifest_key = manifest_key
        logger.info(
            "backup complete run_id=%s artifacts=%d bytes=%d retain_until=%s",
            run_id, len(artifacts), sum(a.size for a in artifacts), retain_until.isoformat(),
        )
        return manifest
    except BackupError as exc:
        logger.error("ALARM: backup FAILED run_id=%s: %s", run_id, exc)
        raise
    except Exception as exc:  # unexpected — still alarm, never swallow
        logger.error("ALARM: backup FAILED run_id=%s: %s", run_id, exc)
        raise BackupError(f"unexpected backup failure: {exc}") from exc
