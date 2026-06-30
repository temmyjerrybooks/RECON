-- =============================================================================
-- Authorization-Gated Recon Platform — Core Schema (migration 001)
-- =============================================================================
-- Design principles:
--   1. APPEND-ONLY observation model. Every "we saw X via source S at time T"
--      is an immutable fact. Current state is DERIVED, never destructively
--      overwritten. This gives the diff loop, audit trail, and multi-source
--      confidence merging almost for free.
--   2. AUTHORIZATION CORE. Nothing active runs without a canonical scope record.
--      The is_in_scope() function is the single chokepoint the orchestrator
--      MUST consult before any active capability fires.
--   3. HYBRID typing. Stable identity/time/provenance live in typed columns;
--      per-asset-type variable attributes live in a JSONB bag.
-- Requires: Postgres 14+  (uses GENERATED columns, range types, GIN/GiST).
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "btree_gist";  -- exclusion constraints w/ ranges

-- -----------------------------------------------------------------------------
-- ENUM-style domains (CHECK constraints keep them readable + migratable)
-- -----------------------------------------------------------------------------
CREATE TYPE asset_kind AS ENUM (
  'organization', 'domain', 'subdomain', 'ip', 'cidr', 'host',
  'port', 'service', 'endpoint', 'parameter', 'certificate',
  'technology', 'cloud_resource', 'email', 'credential_leak_ref'
);

CREATE TYPE edge_kind AS ENUM (
  'owns', 'resolves_to', 'hosts', 'exposes_port', 'runs_service',
  'serves_endpoint', 'has_parameter', 'covered_by_cert', 'uses_technology',
  'redirects_to', 'belongs_to_org', 'related_to'
);

CREATE TYPE engagement_kind AS ENUM (
  'client_pentest', 'client_audit', 'bounty_program', 'vdp', 'internal_test'
);

CREATE TYPE engagement_status AS ENUM (
  'draft', 'active', 'paused', 'closed', 'revoked'
);

-- How a scope was authorized — the provenance of permission itself.
CREATE TYPE auth_source_kind AS ENUM (
  'client_letter', 'bounty_policy', 'vdp_policy', 'manual_grant'
);

-- A scope target is either explicitly approved or explicitly excluded.
CREATE TYPE scope_disposition AS ENUM ('include', 'exclude');

-- How a target string is matched against an observed asset.
CREATE TYPE match_kind AS ENUM (
  'exact', 'domain_suffix', 'ip_address', 'cidr', 'url_glob', 'regex'
);

-- =============================================================================
-- SECTION A — CONTROL PLANE (organizations, engagements, authorization)
-- =============================================================================

CREATE TABLE organizations (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name          text NOT NULL,
  notes         text,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- An engagement is one scoped piece of work. ALL active capability is bound to
-- exactly one engagement, and an engagement is only "live" inside its window.
CREATE TABLE engagements (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  kind          engagement_kind NOT NULL,
  status        engagement_status NOT NULL DEFAULT 'draft',
  name          text NOT NULL,
  -- The active window. Outside this range, active capability is DENIED even if
  -- a target is otherwise in scope. NULL upper bound = open-ended (bounty).
  active_window tstzrange NOT NULL DEFAULT tstzrange(now(), NULL, '[)'),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX engagements_org_idx    ON engagements (organization_id);
CREATE INDEX engagements_status_idx ON engagements (status);

-- The provenance of permission: the actual letter / policy that authorizes work.
-- raw_document_uri points at the stored original (your legal evidence). The
-- adapter that parsed it and when are recorded for auditability.
CREATE TABLE authorization_sources (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  engagement_id   uuid NOT NULL REFERENCES engagements(id),
  kind            auth_source_kind NOT NULL,
  raw_document_uri text,            -- pointer to stored letter/policy snapshot
  raw_document_sha256 text,         -- integrity of the original
  parsed_by_adapter text,           -- e.g. 'hackerone_v2', 'client_letter_v1'
  parsed_at       timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX authsrc_engagement_idx ON authorization_sources (engagement_id);

-- The CANONICAL scope record. Every auth source (client letter, bounty policy,
-- VDP) is normalized by its adapter into exactly this shape. The orchestrator
-- reads ONLY this — so all sources are enforced identically.
CREATE TABLE scope_records (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  engagement_id   uuid NOT NULL REFERENCES engagements(id),
  authorization_source_id uuid REFERENCES authorization_sources(id),
  -- Which active test categories this scope permits (e.g. {'recon_active',
  -- 'web_owasp','auth_probe'}). Empty set = passive-only, no active testing.
  allowed_test_types text[] NOT NULL DEFAULT '{}',
  -- Politeness/safety controls, enforced by workers.
  max_requests_per_minute int,
  -- Allowed testing hours, if the source restricts them (e.g. no business hrs).
  testing_window  tstzrange,
  is_active       boolean NOT NULL DEFAULT true,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX scope_engagement_idx ON scope_records (engagement_id);

-- Individual approved / excluded targets within a scope record.
-- EXCLUDE always wins over INCLUDE (enforced in is_in_scope()).
CREATE TABLE scope_targets (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scope_record_id uuid NOT NULL REFERENCES scope_records(id) ON DELETE CASCADE,
  disposition   scope_disposition NOT NULL,
  match_type    match_kind NOT NULL,
  pattern       text NOT NULL,        -- e.g. '*.example.com', '10.0.0.0/8'
  note          text,
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX scope_targets_record_idx ON scope_targets (scope_record_id);
CREATE INDEX scope_targets_disp_idx   ON scope_targets (disposition);

-- =============================================================================
-- SECTION B — ASSET GRAPH (append-only observation model, temporal)
-- =============================================================================

-- Canonical asset identity. canonical_key is the dedup key within (org, kind),
-- e.g. the normalized hostname, the ip:port, the cert fingerprint. first_seen /
-- last_seen / confidence are DERIVED rollups maintained from observations.
CREATE TABLE assets (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  kind            asset_kind NOT NULL,
  canonical_key   text NOT NULL,
  -- Stable attributes you query/filter on, promoted out of the JSONB bag.
  display_label   text,
  -- Variable per-kind attributes (open ports' banner, tech versions, etc).
  attributes      jsonb NOT NULL DEFAULT '{}'::jsonb,
  first_seen      timestamptz NOT NULL DEFAULT now(),
  last_seen       timestamptz NOT NULL DEFAULT now(),
  -- 0..1 merged confidence across sources that have asserted this asset.
  confidence      real NOT NULL DEFAULT 0.5 CHECK (confidence >= 0 AND confidence <= 1),
  is_live         boolean NOT NULL DEFAULT true,  -- derived: still observed recently
  UNIQUE (organization_id, kind, canonical_key)
);
CREATE INDEX assets_org_kind_idx  ON assets (organization_id, kind);
CREATE INDEX assets_last_seen_idx ON assets (last_seen);
CREATE INDEX assets_attrs_gin     ON assets USING gin (attributes);

-- The immutable spine. One row per (asset, source, observation time). Nothing
-- here is ever UPDATEd or DELETEd — this is the audit-grade history and the
-- substance the diff loop compares across time.
CREATE TABLE asset_observations (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  asset_id      uuid NOT NULL REFERENCES assets(id),
  engagement_id uuid REFERENCES engagements(id),  -- NULL for org-wide passive recon
  source        text NOT NULL,         -- e.g. 'crtsh', 'passivedns', 'shodan'
  observed_at   timestamptz NOT NULL DEFAULT now(),
  attributes    jsonb NOT NULL DEFAULT '{}'::jsonb,
  confidence    real NOT NULL DEFAULT 0.5 CHECK (confidence >= 0 AND confidence <= 1)
);
CREATE INDEX asset_obs_asset_idx ON asset_observations (asset_id, observed_at DESC);
CREATE INDEX asset_obs_time_idx  ON asset_observations (observed_at);
-- Partition by month in production (asset_observations grows fastest).

-- Edges between assets, same temporal-rollup pattern as assets.
CREATE TABLE asset_edges (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  src_asset_id  uuid NOT NULL REFERENCES assets(id),
  dst_asset_id  uuid NOT NULL REFERENCES assets(id),
  kind          edge_kind NOT NULL,
  attributes    jsonb NOT NULL DEFAULT '{}'::jsonb,
  first_seen    timestamptz NOT NULL DEFAULT now(),
  last_seen     timestamptz NOT NULL DEFAULT now(),
  is_live       boolean NOT NULL DEFAULT true,
  UNIQUE (src_asset_id, dst_asset_id, kind)
);
CREATE INDEX edges_src_idx ON asset_edges (src_asset_id, kind);
CREATE INDEX edges_dst_idx ON asset_edges (dst_asset_id, kind);

-- =============================================================================
-- SECTION C — AUDIT LOG (immutable, cross-cutting, the legal shield)
-- =============================================================================
-- Every action of consequence appends here: scope checks, active-test launches,
-- denials, report generation. Append-only by convention + a guard trigger.
CREATE TABLE audit_log (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at            timestamptz NOT NULL DEFAULT now(),
  actor         text NOT NULL,          -- operator id or 'system:worker'
  engagement_id uuid REFERENCES engagements(id),
  action        text NOT NULL,          -- e.g. 'active_test.launch', 'scope.deny'
  target        text,                   -- the asset/host/url acted on
  decision      text,                   -- 'allow' | 'deny' | NULL
  reason        text,
  detail        jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX audit_engagement_idx ON audit_log (engagement_id, at DESC);
CREATE INDEX audit_action_idx     ON audit_log (action, at DESC);

-- Guard: forbid UPDATE/DELETE on the audit log at the DB level.
CREATE OR REPLACE FUNCTION audit_log_is_append_only()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_log is append-only: % rejected', TG_OP;
END;
$$;
CREATE TRIGGER audit_log_no_mutate
  BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION audit_log_is_append_only();

-- =============================================================================
-- SECTION D — THE ENFORCEMENT CHOKEPOINT
-- =============================================================================
-- is_in_scope(): the single function the orchestrator MUST call before any
-- active capability fires against a target. Returns true ONLY if:
--   * the engagement is 'active' and now() falls in its active_window, AND
--   * an active scope record exists and now() is in its testing_window (if set),
--   * AND the target matches at least one 'include' target,
--   * AND the target matches NO 'exclude' target  (exclude always wins).
-- It deliberately does NOT log; callers log the allow/deny to audit_log so the
-- decision and its reason are captured at the call site.

CREATE OR REPLACE FUNCTION target_matches(p_pattern text, p_match match_kind, p_target text)
RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  RETURN CASE p_match
    WHEN 'exact'         THEN lower(p_target) = lower(p_pattern)
    WHEN 'domain_suffix' THEN lower(p_target) = lower(p_pattern)
                              OR lower(p_target) LIKE '%.' || lower(p_pattern)
    WHEN 'ip_address'    THEN p_target = p_pattern
    WHEN 'cidr'          THEN (p_target)::inet <<= (p_pattern)::inet
    WHEN 'url_glob'      THEN lower(p_target) LIKE
                              replace(replace(lower(p_pattern),'%','\%'),'*','%')
    WHEN 'regex'         THEN p_target ~ p_pattern
    ELSE false
  END;
EXCEPTION WHEN others THEN
  -- A malformed pattern must FAIL CLOSED (deny), never accidentally allow.
  RETURN false;
END;
$$;

CREATE OR REPLACE FUNCTION is_in_scope(p_engagement_id uuid, p_target text)
RETURNS boolean LANGUAGE plpgsql STABLE AS $$
DECLARE
  v_ok boolean;
BEGIN
  -- 1. Engagement must be live right now.
  PERFORM 1 FROM engagements e
   WHERE e.id = p_engagement_id
     AND e.status = 'active'
     AND e.active_window @> now();
  IF NOT FOUND THEN
    RETURN false;                       -- fail closed: no live engagement
  END IF;

  -- 2. Exclusions win unconditionally.
  PERFORM 1
    FROM scope_records sr
    JOIN scope_targets st ON st.scope_record_id = sr.id
   WHERE sr.engagement_id = p_engagement_id
     AND sr.is_active
     AND st.disposition = 'exclude'
     AND target_matches(st.pattern, st.match_type, p_target);
  IF FOUND THEN
    RETURN false;                       -- explicit out-of-scope hard stop
  END IF;

  -- 3. Must match at least one inclusion, within a valid testing window.
  SELECT true INTO v_ok
    FROM scope_records sr
    JOIN scope_targets st ON st.scope_record_id = sr.id
   WHERE sr.engagement_id = p_engagement_id
     AND sr.is_active
     AND (sr.testing_window IS NULL OR sr.testing_window @> now())
     AND st.disposition = 'include'
     AND target_matches(st.pattern, st.match_type, p_target)
   LIMIT 1;

  RETURN COALESCE(v_ok, false);         -- no inclusion match => deny
END;
$$;

-- Convenience: a guarded wrapper that records the decision to the audit log,
-- so callers can't forget to. Returns the boolean decision.
CREATE OR REPLACE FUNCTION check_and_log_scope(
  p_engagement_id uuid, p_target text, p_actor text, p_action text)
RETURNS boolean LANGUAGE plpgsql AS $$
DECLARE
  v_allow boolean := is_in_scope(p_engagement_id, p_target);
BEGIN
  INSERT INTO audit_log (actor, engagement_id, action, target, decision, reason)
  VALUES (p_actor, p_engagement_id, p_action, p_target,
          CASE WHEN v_allow THEN 'allow' ELSE 'deny' END,
          CASE WHEN v_allow THEN 'target in authorized scope'
               ELSE 'target NOT in authorized scope' END);
  RETURN v_allow;
END;
$$;

-- =============================================================================
-- End migration 001.
-- =============================================================================
