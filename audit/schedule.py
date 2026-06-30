"""Wiring the offsite backup into config + a nightly schedule.

`run_scheduled_backup(settings)` is the testable core: build the object store from
settings and run one backup. `scripts/backup_now.py` calls it for ad-hoc/cron-by-OS
use; `make_worker_settings()` is the arq cron skeleton (lazy import — needs Redis).
Storage secrets come from Settings (env / secret store), never the repo.
"""
from __future__ import annotations

import logging

from common.config import Settings, get_settings

from .backup import BackupError, BackupManifest, run_backup
from .objectstore import S3Config, S3ObjectStore

logger = logging.getLogger("recon.audit.backup")

# Nightly. arq cron uses hour/minute sets; 03:17 UTC keeps it off the hour.
BACKUP_HOUR = 3
BACKUP_MINUTE = 17


def _store_from_settings(settings: Settings) -> S3ObjectStore:
    import httpx

    cfg = S3Config(
        endpoint=settings.backup_s3_endpoint,
        region=settings.backup_s3_region,
        bucket=settings.backup_s3_bucket,
        access_key_id=settings.backup_s3_access_key_id,
        secret_access_key=settings.backup_s3_secret_access_key,
    )
    if not cfg.is_configured:
        raise BackupError(
            "object storage is not configured — set RECON_BACKUP_S3_ENDPOINT/BUCKET/"
            "ACCESS_KEY_ID/SECRET_ACCESS_KEY (see .env.example)"
        )
    # 60s timeout suits modest DBs; large DBs should stream/multipart (follow-up).
    return S3ObjectStore(cfg, httpx.AsyncClient(timeout=60.0))


async def run_scheduled_backup(settings: Settings | None = None) -> BackupManifest:
    """One backup run from settings. Raises BackupError (already alarmed) on failure."""
    settings = settings or get_settings()
    store = _store_from_settings(settings)
    try:
        return await run_backup(
            store,
            database_url=settings.backup_database_url or settings.database_url,
            pg_dump_argv=list(settings.backup_pg_dump_argv),
            lock_days=settings.backup_object_lock_days,
        )
    finally:
        client = getattr(store, "_client", None)
        if client is not None:
            await client.aclose()


def make_worker_settings():  # pragma: no cover - requires arq + Redis at runtime
    """arq WorkerSettings exposing a nightly backup cron. Lazy import so the module
    loads without arq installed."""
    from arq import cron

    async def nightly_backup(ctx) -> None:
        await run_scheduled_backup()

    class WorkerSettings:
        cron_jobs = [cron(nightly_backup, hour={BACKUP_HOUR}, minute={BACKUP_MINUTE})]

    return WorkerSettings
