-- =============================================================================
-- Migration 003 — Monitoring: collection runs + diff/liveness support (Phase 3).
-- =============================================================================
-- Liveness is RUN-DRIVEN, not clock-driven: an asset's is_live only changes as a
-- result of a collection run that COMPLETED SUCCESSFULLY (a source outage must
-- never make the surface flap to REMOVED). collection_runs is that unit; the diff
-- engine reconciles each successful run against the append-only observation spine.
--
-- All additions are additive (§ "extend, don't rewrite"): new table + nullable
-- columns only. The portal's change_events columns are untouched.
-- =============================================================================

CREATE TYPE collection_run_status AS ENUM ('running', 'success', 'failed');

CREATE TABLE collection_runs (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id),
  engagement_id   uuid REFERENCES engagements(id),
  source          text NOT NULL,                 -- e.g. 'crtsh'
  scope           text[] NOT NULL DEFAULT '{}',  -- apex domains this run covered
  status          collection_run_status NOT NULL DEFAULT 'running',
  started_at      timestamptz NOT NULL DEFAULT now(),
  finished_at     timestamptz,
  observed_count  int NOT NULL DEFAULT 0,
  error           text
);
CREATE INDEX collection_runs_org_idx ON collection_runs (organization_id, started_at DESC);
CREATE INDEX collection_runs_src_idx ON collection_runs (organization_id, source, status, started_at DESC);

-- Stamp each observation with the run that produced it, so "did this successful
-- run observe asset A?" is an exact lookup (not a time-window heuristic).
ALTER TABLE asset_observations ADD COLUMN IF NOT EXISTS run_id uuid REFERENCES collection_runs(id);
CREATE INDEX IF NOT EXISTS asset_obs_run_idx ON asset_observations (run_id);

-- Richer per-change detail for the diff feed (the portal's existing columns stay).
ALTER TABLE change_events ADD COLUMN IF NOT EXISTS detail jsonb NOT NULL DEFAULT '{}'::jsonb;
-- Idempotency guard for change emission (one NEW per asser per run, etc.).
ALTER TABLE change_events ADD COLUMN IF NOT EXISTS run_id uuid REFERENCES collection_runs(id);
ALTER TABLE change_events ADD COLUMN IF NOT EXISTS asset_id uuid REFERENCES assets(id);

-- ---- RLS for the new table (org-scoped, same pattern as migration 002) -------
GRANT SELECT, INSERT, UPDATE ON collection_runs TO recon_app;

ALTER TABLE collection_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE collection_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY p_tenant ON collection_runs FOR ALL
  USING (organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid)
  WITH CHECK (organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid);

-- =============================================================================
-- End migration 003.
-- =============================================================================
