"""Phase-10 live demo: full backup -> Object Lock -> verify -> restore, against the
real `recon` DB (with its live Acme/Globex/findings/audit data).

Ships to an in-process S3-compatible store (no cloud creds needed offline); the
SigV4 client + Object-Lock + checksum + pg_restore paths are the real ones. Proves
the shipped copy is locked, checksums verify, and a restore into a fresh database
reconstructs the data — including the append-only audit_log.

    python scripts/backup_demo.py
"""
from __future__ import annotations

import asyncio
import datetime as dt
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audit.backup import run_backup  # noqa: E402
from audit.objectstore import S3Config, S3ObjectStore  # noqa: E402
from audit.restore import verify_and_restore  # noqa: E402

# Load the in-process S3 mock from the test tree.
_spec = importlib.util.spec_from_file_location(
    "fake_s3", os.path.join(ROOT, "tests", "audit", "fake_s3.py")
)
_fake = importlib.util.module_from_spec(_spec)
sys.modules["fake_s3"] = _fake  # register before exec so @dataclass can introspect
_spec.loader.exec_module(_fake)

CONTAINER = "recon-pg"
DB_URL = os.environ.get("RECON_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/recon")
RESTORE_DB = "recon_restore_demo"
RESTORE_URL = DB_URL.rsplit("/", 1)[0] + "/" + RESTORE_DB


async def _run(*argv, stdin=None):
    p = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE if stdin is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await p.communicate(input=stdin)
    return p.returncode, out, err


async def main() -> None:
    import asyncpg

    fake = _fake.FakeS3("sentinel-audit-offsite")
    store = S3ObjectStore(
        S3Config("http://fake-s3", "auto", "sentinel-audit-offsite", "AKIA_DEMO", "demo-secret"),
        fake.client(),
    )
    pg_dump = ["docker", "exec", "-i", CONTAINER, "pg_dump"]
    pg_restore = ["docker", "exec", "-i", CONTAINER, "pg_restore"]

    print("== backup (real pg_dump of recon -> in-process S3 under Object Lock) ==")
    manifest = await run_backup(store, database_url=DB_URL, pg_dump_argv=pg_dump, lock_days=30, prefix="demo")
    now = dt.datetime.now(dt.timezone.utc)
    for a in manifest.artifacts:
        head = await store.head_object(a.key)
        locked = head.retain_until and head.retain_until > now
        print(f"  {a.name:16} {a.size:>9} bytes  sha256={a.sha256[:16]}…  lock_until={head.retain_until:%Y-%m-%d} ({'LOCKED' if locked else 'OPEN'})")
    print(f"  manifest -> {manifest.manifest_key}")

    print("\n== WORM check: delete a shipped copy while locked ==")
    c = fake.client()
    try:
        rc = await c.delete(f"http://fake-s3/sentinel-audit-offsite/{manifest.artifacts[0].key}")
        print(f"  DELETE locked object -> HTTP {rc.status_code} (403 = undeletable, as required)")
    finally:
        await c.aclose()

    print("\n== restore (verify checksums -> pg_restore into fresh DB) ==")
    await _run("docker", "exec", CONTAINER, "dropdb", "-U", "postgres", "--if-exists", RESTORE_DB)
    rc, _, err = await _run("docker", "exec", CONTAINER, "createdb", "-U", "postgres", RESTORE_DB)
    if rc != 0:
        raise SystemExit(f"createdb failed: {err.decode()}")
    restored = await verify_and_restore(
        store, manifest.manifest_key, pg_restore_argv=pg_restore, target_database_url=RESTORE_URL
    )
    print(f"  checksums verified for {len(restored.artifacts)} artifact(s); pg_restore OK")

    conn = await asyncpg.connect(RESTORE_URL)
    try:
        orgs = await conn.fetchval("SELECT count(*) FROM organizations")
        findings = await conn.fetchval("SELECT count(*) FROM findings")
        audits = await conn.fetchval("SELECT count(*) FROM audit_log")
        print(f"  restored DB: organizations={orgs} findings={findings} audit_log={audits}")
    finally:
        await conn.close()
    await _run("docker", "exec", CONTAINER, "dropdb", "-U", "postgres", "--if-exists", RESTORE_DB)
    print("\n(restore verified; demo DB dropped)")


if __name__ == "__main__":
    asyncio.run(main())
