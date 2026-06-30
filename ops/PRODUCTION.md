# Production hardening & operations (Phase 10)

This is the operator-facing review + runbook for running Sentinel safely in
production. It covers the offsite backup/restore, secret handling, rate limiting,
and the production-config checks required by §8 / §10.

---

## 1. Offsite backup + audit shipping (WORM)

**What runs:** `audit/backup.py::run_backup` performs a nightly `pg_dump` (custom
format) of the whole database **and** a dedicated export of `audit_log`, checksums
each artifact (sha256), writes a `manifest.json`, and ships all three to
S3-compatible object storage (Cloudflare R2 or Backblaze B2) under **Object Lock
COMPLIANCE** retention.

**Why COMPLIANCE:** in COMPLIANCE mode a shipped copy cannot be overwritten or
deleted until its retain-until date — *not even by the account root*. An audit
trail an operator can delete isn't evidence. The shipped audit copy is therefore
write-once for `RECON_BACKUP_OBJECT_LOCK_DAYS`.

### Bucket setup (once)
- Create the bucket with **Object Lock enabled** (must be set at creation):
  - **Cloudflare R2:** create bucket, enable Object Lock; endpoint
    `https://<account>.r2.cloudflarestorage.com`, region `auto`.
  - **Backblaze B2:** create a bucket with Object Lock; use the S3-compatible
    endpoint `https://s3.<region>.backblazeb2.com`.
- Optionally set a **default retention** on the bucket as defense-in-depth (so a
  copy is locked even if the client omitted the header).

### Shipping credential — least privilege
Provision a token used ONLY for shipping, with **PutObject but NOT
DeleteObject/overwrite** where the provider allows scoping (R2 API tokens / B2
application keys). Combined with Object Lock, even a stolen shipping key cannot
remove a shipped copy. Store it in the secret store; set:

```
RECON_BACKUP_S3_ENDPOINT, RECON_BACKUP_S3_REGION, RECON_BACKUP_S3_BUCKET,
RECON_BACKUP_S3_ACCESS_KEY_ID, RECON_BACKUP_S3_SECRET_ACCESS_KEY,
RECON_BACKUP_OBJECT_LOCK_DAYS   # e.g. 30
```

### Scheduling
Either of:
- **arq cron** — `audit/schedule.py::make_worker_settings()` exposes a nightly
  cron (03:17 UTC) calling `run_scheduled_backup()`. Run it in the worker process
  (needs Redis).
- **OS cron / systemd timer** — `scripts/backup_now.py` runs one backup and exits
  non-zero on failure (so the timer alarms):
  ```
  17 3 * * *  cd /srv/recon && /srv/recon/.venv/bin/python scripts/backup_now.py
  ```

### Failure handling (alarms, never silent)
`run_backup` logs `ALARM: backup FAILED …` at ERROR and raises `BackupError`;
`backup_now.py` exits non-zero. Wire your log pipeline / cron-failure mail /
healthcheck (e.g. a dead-man's-switch ping on success) to surface this.

### Restore runbook (TESTED — see `tests/audit/test_backup_restore.py`)
The restore path is exercised end-to-end by the suite against an in-process
S3-compatible mock + real `pg_dump`/`pg_restore`: ship → verify checksums →
`pg_restore` into a fresh DB → assert the data is present. To restore manually:

```python
from audit.objectstore import S3Config, S3ObjectStore
from audit.restore import verify_and_restore
import httpx, asyncio

store = S3ObjectStore(S3Config(...creds...), httpx.AsyncClient(timeout=60))
asyncio.run(verify_and_restore(
    store, "recon/<run_id>/manifest.json",
    pg_restore_argv=["pg_restore"],
    target_database_url="postgresql://…/recon_restored",
))
```
`verify_and_restore` refuses to restore if any artifact's sha256 doesn't match the
manifest (a corrupted/truncated copy fails loud, never silently "restores").

---

## 2. Secret handling review

- **All secrets via `pydantic-settings`** (env / `.env` / secret store), `RECON_`
  prefix — see `common/config.py` + `.env.example`. No secret has a non-empty
  default (test: `test_secret_config_fields_default_empty`).
- **`.env` is git-ignored**; only `.env.example` (placeholders) is committed.
- **Bearer tokens are stored hashed** (`app_users.secret_sha256`); the raw secret
  is shown once at mint and never persisted (§1.C). Auth compares in constant time.
- **Nothing secret is logged.** The backup logs run ids/sizes/retention, never the
  DSN password or storage key (test: `test_backup_does_not_log_secrets`). The DSN
  is passed to `pg_dump` as the last argv and never logged.
- **No secret literals in source** — heuristic scan over the non-test tree for AWS
  keys / private-key blocks (test: `test_no_secret_literals_in_source`).
- **Client data = crown jewels:** local dump artifacts are git-ignored
  (`*.dump`, `backups/`); keep them off shared disks; rely on the offsite WORM copy.

---

## 3. API rate limiting

- `api/ratelimit.py::RateLimitMiddleware` — token bucket, keyed by the principal's
  public token id (authenticated) else client IP. `429` + `Retry-After` on
  exhaustion. Health + CORS preflight exempt. Defaults:
  `RECON_RATE_LIMIT_PER_MINUTE=240`, `RECON_RATE_LIMIT_BURST=60`,
  `RECON_RATE_LIMIT_ENABLED=true`.
- CORS wraps the limiter, so a `429` still carries CORS headers (browser-readable).
- **Multi-process note:** state is in-process. Behind multiple API workers / HA,
  back the bucket with Redis (same interface) so limits are global. Behind a proxy,
  ensure the real client IP reaches the app (trusted `X-Forwarded-For`) before
  relying on per-IP limits; per-principal limits are unaffected.

---

## 4. Production-config review

- **`RECON_ENVIRONMENT` gate:** the demo seed refuses to run unless `dev`
  (`scripts/seed_demo.py`) — dev tokens can never be minted into a prod DB. Set
  `RECON_ENVIRONMENT=prod`.
- **Least-privilege DB role:** the API must connect as a NON-superuser LOGIN role
  that is a member of `recon_app` (the RLS subject entered via `SET LOCAL ROLE`).
  A superuser/`BYPASSRLS` connection would defeat RLS — see `common/config.py` and
  migration 002. Verify: `RECON_DATABASE_URL` points at that login role; the role
  has no `SUPERUSER`/`BYPASSRLS`.
- **CORS:** set `RECON_CORS_ORIGINS` to the exact portal origin(s); methods limited
  to GET/POST, headers to Authorization/Content-Type (`api/main.py`).
- **TLS / headers:** terminate TLS at the reverse proxy; add HSTS + standard
  security headers there.

---

## 5. Dependency pinning (reproducible builds)

- **Python:** `requirements.txt` + `requirements-dev.txt` pin every package to an
  exact `==` version.
- **Portal:** `portal/package.json` uses exact versions and `package-lock.json` is
  committed (run `npm ci` for reproducible installs).
- **Advisories:** run `pip-audit` / `npm audit` in CI on a networked runner; this
  air-gapped dev box can't fetch the advisory DB. None of the pinned versions had
  known criticals at pin time; re-check on each bump.
