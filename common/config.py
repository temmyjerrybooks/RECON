"""Application settings (pydantic-settings). Secrets come from env / .env, never
from the repo (§8). Imported only by the API/worker processes — the asset-graph
unit tests do not pull this in, so pydantic-settings is not a test dependency.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="RECON_", extra="ignore")

    # Postgres DSN. In production this must point at a NON-superuser login role
    # that is a member of `db_app_role` (so RLS actually applies).
    database_url: str = "postgresql://localhost:5432/recon"
    # The RLS-subject role entered via SET LOCAL ROLE on each request.
    db_app_role: str = "recon_app"
    db_pool_min: int = 1
    db_pool_max: int = 10

    # Origins allowed to call the API with credentials (the portal).
    cors_origins: list[str] = ["http://localhost:5173"]

    environment: str = "dev"

    # --- Session authentication (cookie-based login) --------------------------
    session_cookie_name: str = "recon_session"
    session_ttl_hours: int = 12
    # Secure flag is forced on outside dev; in dev it's relaxed so the cookie works
    # over plain http (e.g. ASGI test client). SameSite=lax suits the SPA + the
    # Cloudflare Access redirect flow; state-changing requests add a CSRF token.
    session_cookie_secure: bool = True
    session_cookie_samesite: str = "lax"
    # Stricter brute-force cap on the login endpoint, on TOP of the global limiter.
    login_rate_per_minute: int = 5
    login_rate_burst: int = 5

    @property
    def cookie_secure(self) -> bool:
        """Secure cookies everywhere except dev (so http test/dev clients work)."""
        return self.session_cookie_secure and self.environment != "dev"

    @property
    def is_dev(self) -> bool:
        return self.environment == "dev"

    # --- API rate limiting (per principal token, else per client IP) ----------
    rate_limit_per_minute: int = 240   # sustained req/min per caller
    rate_limit_burst: int = 60         # bucket capacity (short spikes)
    rate_limit_enabled: bool = True

    # --- Offsite backup target (object storage; R2 / B2 — S3-compatible) ------
    # Secrets come from env / secret store ONLY (RECON_BACKUP_S3_*); never the repo.
    # The shipping credential should be write/put-only at the provider (no delete/
    # overwrite) so a shipped audit copy can't be removed even with these keys.
    backup_s3_endpoint: str = ""             # e.g. https://<acct>.r2.cloudflarestorage.com
    backup_s3_region: str = "auto"           # R2: "auto"; B2: e.g. "us-west-004"
    backup_s3_bucket: str = ""
    backup_s3_access_key_id: str = ""
    backup_s3_secret_access_key: str = ""
    # WORM retention for shipped copies. The bucket must have Object Lock enabled;
    # we set COMPLIANCE mode so not even these credentials can delete/overwrite a
    # copy before it expires — an audit trail you can delete isn't evidence.
    backup_object_lock_days: int = 30
    # pg_dump / pg_restore invocation. Default assumes the binaries are on PATH;
    # override (e.g. a docker-exec prefix) where they live elsewhere.
    backup_pg_dump_argv: list[str] = ["pg_dump"]
    backup_pg_restore_argv: list[str] = ["pg_restore"]
    # Where the dump connects (defaults to database_url if blank). Useful when the
    # dumper runs inside a container whose localhost is the DB.
    backup_database_url: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
