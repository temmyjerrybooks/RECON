"""Run one offsite backup now (cron-by-OS entrypoint, or ad-hoc).

Reads all config from the environment (RECON_BACKUP_S3_* etc — see .env.example),
ships a checksummed pg_dump + dedicated audit_log export to object storage under
Object Lock, prints the manifest, and EXITS NON-ZERO on failure so a cron wrapper
or systemd timer alarms instead of silently skipping.

    # nightly via OS cron (alternative to the arq cron in audit/schedule.py):
    17 3 * * *  cd /srv/recon && /srv/recon/.venv/bin/python scripts/backup_now.py
"""
from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit.backup import BackupError  # noqa: E402
from audit.schedule import run_scheduled_backup  # noqa: E402


async def main() -> int:
    try:
        manifest = await run_scheduled_backup()
    except BackupError as exc:
        print(f"BACKUP FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"backup ok: run_id={manifest.run_id} db={manifest.database}")
    print(f"  retain_until={manifest.retention_until.isoformat()} (Object Lock COMPLIANCE)")
    for a in manifest.artifacts:
        print(f"  {a.name:16} {a.size:>10} bytes  sha256={a.sha256[:16]}…  -> {a.key}")
    print(f"  manifest -> {manifest.manifest_key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
