-- =============================================================================
-- Migration 009 — Real session authentication (email/password + server sessions).
-- =============================================================================
-- Additive (CLAUDE.md §6): the existing token columns on app_users stay; the
-- dev-token path is preserved for dev only. We add:
--   * app_users.email + app_users.password_hash  (password login)
--   * a sessions table                            (server-issued, revocable cookies)
--
-- Passwords: only a KDF hash is stored (scrypt string), NEVER plaintext.
-- Session cookie: a high-entropy token whose sha256 we store (token_sha256). The
-- raw token is shown to the browser once (the cookie) and never persisted.
-- =============================================================================

ALTER TABLE app_users ADD COLUMN IF NOT EXISTS email         text;
ALTER TABLE app_users ADD COLUMN IF NOT EXISTS password_hash text;  -- KDF string; NULL = no password login
-- Case-insensitive unique email without requiring the citext extension.
CREATE UNIQUE INDEX IF NOT EXISTS app_users_email_lower_idx
  ON app_users (lower(email)) WHERE email IS NOT NULL;

-- Server-side sessions (the cookie auth backing store).
--   token_sha256 — sha256 of the cookie's random token (we never store the raw token)
--   csrf_token   — synchronizer token required on state-changing requests
--   revoked_at   — logout / admin revoke sets this; expiry is enforced too
-- Like app_users, this is an AUTHENTICATION table consulted BEFORE any tenant
-- context exists, so it is intentionally NOT under RLS. It holds no tenant data and
-- only hashes, so read access leaks no usable credential.
CREATE TABLE IF NOT EXISTS sessions (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
  token_sha256  text NOT NULL UNIQUE,
  csrf_token    text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL,
  revoked_at    timestamptz
);
CREATE INDEX IF NOT EXISTS sessions_user_idx   ON sessions (user_id);
CREATE INDEX IF NOT EXISTS sessions_expiry_idx ON sessions (expires_at);

-- The non-privileged API role manages sessions: create (login), read (auth),
-- update (revoke), delete (cleanup of expired rows). No RLS on this table.
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO recon_app;

-- =============================================================================
-- End migration 009.
-- =============================================================================
