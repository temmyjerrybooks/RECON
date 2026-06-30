-- =============================================================================
-- Migration 002 — Portal support: principals, finding/change/triage/report
-- tables, and the Row-Level Security backstop for multi-tenant isolation (§7).
-- =============================================================================
-- Tenant model:
--   * organization_id is the tenant boundary. A client of org B must never read
--     org A's rows — enforced HERE, in the database, not just in the API.
--   * RLS policies key off per-request GUCs the API sets at the start of each
--     authenticated DB transaction:
--         app.current_org         uuid   (required)
--         app.current_role        text   ('operator' | 'client')
--         app.current_engagement  uuid   (clients are pinned to one engagement)
--   * Unset/blank GUC => the comparison is NULL => the row is excluded. Fail closed.
--
-- The API runs under a NON-privileged role (recon_app) that is subject to RLS.
-- Superusers/owners bypass RLS by default, so we FORCE RLS on every tenant table
-- (and the app must NOT connect as a superuser in production).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Non-privileged application role (RLS-subject). Created NOLOGIN; it is entered
-- via SET LOCAL ROLE per request. In production, create a LOGIN role that is a
-- member of recon_app (or ALTER ROLE recon_app LOGIN PASSWORD '…') and point the
-- app's DATABASE_URL at it. It must NOT have SUPERUSER or BYPASSRLS.
-- -----------------------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'recon_app') THEN
    CREATE ROLE recon_app NOSUPERUSER NOINHERIT NOCREATEDB NOCREATEROLE;
  END IF;
END $$;

-- -----------------------------------------------------------------------------
-- RoE potency dial on the engagement (the operator sets it once; Phase 6 gates
-- on it, the portal displays it). 0 = passive-only … 4 = max aggression.
-- -----------------------------------------------------------------------------
ALTER TABLE engagements ADD COLUMN IF NOT EXISTS roe_level int NOT NULL DEFAULT 0
  CHECK (roe_level BETWEEN 0 AND 4);
ALTER TABLE engagements ADD COLUMN IF NOT EXISTS roe_text text;

-- -----------------------------------------------------------------------------
-- Principals. The bearer token is stored ONLY as a sha256 hash (never raw) —
-- treat client credentials as crown jewels (§1.C).
-- -----------------------------------------------------------------------------
CREATE TYPE app_role AS ENUM ('operator', 'client');

CREATE TABLE app_users (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  -- Clients are pinned to exactly one engagement; operators may default to one.
  engagement_id   uuid REFERENCES engagements(id),
  role            app_role NOT NULL,
  display_name    text NOT NULL,
  -- Bearer token = "<token_id>.<secret>". token_id is a public lookup handle;
  -- only the secret's sha256 is stored. Auth verifies the secret in constant time.
  token_id        text NOT NULL UNIQUE,
  secret_sha256   text NOT NULL,
  is_active       boolean NOT NULL DEFAULT true,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX app_users_org_idx ON app_users (organization_id);

-- -----------------------------------------------------------------------------
-- Finding lifecycle (Phase 7 will enrich scoring; this is the storage shape the
-- portal reads). Tenant-scoped by org AND engagement.
-- -----------------------------------------------------------------------------
CREATE TABLE findings (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  engagement_id   uuid NOT NULL REFERENCES engagements(id),
  code            text NOT NULL,            -- e.g. 'F-2026-031'
  severity        text NOT NULL CHECK (severity IN ('Critical','High','Medium','Low','Info')),
  title           text NOT NULL,
  asset           text,
  status          text NOT NULL DEFAULT 'open'
                    CHECK (status IN ('open','triaged','validated','reported','resolved')),
  found_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (engagement_id, code)
);
CREATE INDEX findings_eng_idx ON findings (engagement_id, found_at DESC);

-- Change events surfaced by the diff loop (Phase 3 will emit these).
CREATE TABLE change_events (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  engagement_id   uuid REFERENCES engagements(id),   -- NULL = org-wide passive
  change_type     text NOT NULL CHECK (change_type IN ('new','changed','removed')),
  title           text NOT NULL,
  asset           text NOT NULL,
  source          text NOT NULL,
  signal          int  NOT NULL DEFAULT 0,
  at              timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX change_events_eng_idx ON change_events (engagement_id, at DESC);

-- Triage signals (Phase 4 will score/rank these).
CREATE TABLE triage_signals (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  engagement_id   uuid REFERENCES engagements(id),
  signal          int  NOT NULL,
  severity_class  text NOT NULL CHECK (severity_class IN ('crit','high','med','low')),
  headline        text NOT NULL,
  rationale       text NOT NULL,
  asset           text NOT NULL,
  status          text NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued','investigating','dismissed','promoted')),
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX triage_eng_idx ON triage_signals (engagement_id, signal DESC);

-- Generated deliverables (Phase 8 fills the body/URI; portal lists them).
CREATE TABLE reports (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  engagement_id   uuid NOT NULL REFERENCES engagements(id),
  code            text NOT NULL,
  title           text NOT NULL,
  format          text NOT NULL DEFAULT 'PDF',
  finding_count   int  NOT NULL DEFAULT 0,
  document_uri    text,
  generated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX reports_eng_idx ON reports (engagement_id, generated_at DESC);

-- =============================================================================
-- Row-Level Security
-- =============================================================================
-- Reusable predicate fragments (inlined per policy):
--   org match:   organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid
--   is operator: current_setting('app.current_role', true) = 'operator'
--   eng match:   engagement_id   = NULLIF(current_setting('app.current_engagement', true),'')::uuid
-- NULLIF(...,'')::uuid keeps an unset/blank GUC from raising — it becomes NULL,
-- the comparison is NULL, and the row is excluded (fail closed).

-- The API role can read/write rows; RLS narrows WHICH rows. DELETE is never
-- granted on audit_log (and the 001 trigger blocks UPDATE/DELETE regardless).
GRANT USAGE ON SCHEMA public TO recon_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO recon_app;
GRANT SELECT, USAGE ON ALL SEQUENCES IN SCHEMA public TO recon_app;
-- audit_log: append + read only (no update/delete).
REVOKE UPDATE ON audit_log FROM recon_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO recon_app;

-- app_users is the authentication table: looked up by exact token hash BEFORE a
-- tenant context exists, so it is intentionally not RLS-restricted. Tokens are
-- stored hashed, so read access does not leak a usable credential.
GRANT SELECT ON app_users TO recon_app;

-- Helper: enable + FORCE rls and attach the standard tenant policy.
DO $$
DECLARE
  t text;
  org_tables   text[] := ARRAY['organizations','engagements','assets','findings',
                               'change_events','triage_signals','reports'];
BEGIN
  -- Tables that carry organization_id directly.
  FOREACH t IN ARRAY org_tables LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
  END LOOP;

  -- organizations: the tenant row itself.
  EXECUTE $p$
    CREATE POLICY p_tenant ON organizations FOR ALL
      USING (id = NULLIF(current_setting('app.current_org', true),'')::uuid)
      WITH CHECK (id = NULLIF(current_setting('app.current_org', true),'')::uuid)$p$;

  -- engagements: operator sees all in-org; client only its own engagement.
  EXECUTE $p$
    CREATE POLICY p_tenant ON engagements FOR ALL
      USING (
        organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid
        AND (current_setting('app.current_role', true) = 'operator'
             OR id = NULLIF(current_setting('app.current_engagement', true),'')::uuid))
      WITH CHECK (organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid)$p$;

  -- assets: org-level surface (assets are not engagement-tagged in schema 001).
  EXECUTE $p$
    CREATE POLICY p_tenant ON assets FOR ALL
      USING (organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid)
      WITH CHECK (organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid)$p$;

  -- engagement-scoped data: client is additionally pinned to its engagement
  -- (org-wide rows with NULL engagement_id stay visible to clients too).
  FOREACH t IN ARRAY ARRAY['findings','change_events','triage_signals','reports'] LOOP
    EXECUTE format($p$
      CREATE POLICY p_tenant ON %I FOR ALL
        USING (
          organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid
          AND (current_setting('app.current_role', true) = 'operator'
               OR engagement_id IS NOT DISTINCT FROM NULLIF(current_setting('app.current_engagement', true),'')::uuid
               OR engagement_id IS NULL))
        WITH CHECK (organization_id = NULLIF(current_setting('app.current_org', true),'')::uuid)$p$, t);
  END LOOP;
END $$;

-- Tables without a direct organization_id are gated by membership in an already
-- RLS-filtered parent (the subquery is itself subject to RLS — clean cascade).
ALTER TABLE authorization_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE authorization_sources FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON authorization_sources FOR ALL
  USING (engagement_id IN (SELECT id FROM engagements))
  WITH CHECK (engagement_id IN (SELECT id FROM engagements));

ALTER TABLE scope_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE scope_records FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON scope_records FOR ALL
  USING (engagement_id IN (SELECT id FROM engagements))
  WITH CHECK (engagement_id IN (SELECT id FROM engagements));

ALTER TABLE scope_targets ENABLE ROW LEVEL SECURITY;
ALTER TABLE scope_targets FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON scope_targets FOR ALL
  USING (scope_record_id IN (SELECT id FROM scope_records))
  WITH CHECK (scope_record_id IN (SELECT id FROM scope_records));

ALTER TABLE asset_observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE asset_observations FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON asset_observations FOR ALL
  USING (asset_id IN (SELECT id FROM assets))
  WITH CHECK (asset_id IN (SELECT id FROM assets));

ALTER TABLE asset_edges ENABLE ROW LEVEL SECURITY;
ALTER TABLE asset_edges FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON asset_edges FOR ALL
  USING (src_asset_id IN (SELECT id FROM assets))
  WITH CHECK (src_asset_id IN (SELECT id FROM assets));

-- audit_log: operator-only read, within the operator's org. Append allowed for
-- the app role; UPDATE/DELETE blocked by grants + the 001 trigger.
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log FORCE ROW LEVEL SECURITY;
CREATE POLICY p_read ON audit_log FOR SELECT
  USING (current_setting('app.current_role', true) = 'operator'
         AND engagement_id IN (SELECT id FROM engagements));
CREATE POLICY p_append ON audit_log FOR INSERT
  WITH CHECK (true);   -- workers append; the row's engagement is validated upstream

-- =============================================================================
-- End migration 002.
-- =============================================================================
