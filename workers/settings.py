"""arq WorkerSettings for the recon scheduler (passive plane).

Run with:  arq workers.settings.WorkerSettings

Low concurrency by design (max_jobs small) so a background spike can't crowd a
co-located, latency-sensitive workload. The scheduled job here is the nightly
offsite backup cron (audit/schedule.py) — implemented + tested.

NOTE: the passive-recon diff-loop sweep (monitoring/scheduler.py) is NOT yet
enrolled here — it needs the active-engagement DB enumeration glue
(make_worker_settings raises NotImplementedError pending that wiring). The worker
runs cleanly with the backup cron; the sweep is a tracked follow-up.
"""
from __future__ import annotations

import os

from arq import cron
from arq.connections import RedisSettings

from audit.schedule import BACKUP_HOUR, BACKUP_MINUTE, run_scheduled_backup


async def nightly_backup(ctx) -> None:
    # Ships pg_dump + audit export to object storage under Object Lock. Alarms (logs)
    # + raises on failure; without RECON_BACKUP_S3_* configured it alarms and is a
    # no-op (expected until creds are provisioned).
    await run_scheduled_backup()


class WorkerSettings:
    redis_settings = RedisSettings(host=os.environ.get("RECON_REDIS_HOST", "recon-redis"))
    cron_jobs = [cron(nightly_backup, hour={BACKUP_HOUR}, minute={BACKUP_MINUTE})]
    max_jobs = 2          # low concurrency — yields to co-located workloads
    job_timeout = 1800
