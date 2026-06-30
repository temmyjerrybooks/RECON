-- =============================================================================
-- Migration 010 — engagement_jobs: operator-dispatched active-plane jobs.
-- =============================================================================
-- The "Engage" bridge. The CONTROL plane is the source of truth for jobs; the
-- active-plane agent claims a queued job, runs the GATED pipeline (recon →
-- validation → non-destructive exploitation per RoE), and writes status / findings
-- / audit back here. The operator drives it from the portal and approves the
-- pause-on-critical stops.
--
-- Dispatching a job does NOT weaken the authorization binding:
--   * the API refuses to create a job for an engagement that has no ACTIVE scope
--     with at least one in-scope target (the persisted authorization record), and
--   * the active-plane runner still calls authorize_active_test() per target, and
--     the egress backstop still applies. This table only carries intent + status.
--
-- Additive (§6): new table only; nothing existing is altered.
-- =============================================================================

CREATE TABLE IF NOT EXISTS engagement_jobs (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id    uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  engagement_id      uuid NOT NULL REFERENCES engagements(id)   ON DELETE CASCADE,
  kind               text NOT NULL DEFAULT 'recon',   -- recon | validate | exploit | full
  -- queued -> claimed -> running -> (paused_approval -> approved -> running)* -> done|failed|canceled
  status             text NOT NULL DEFAULT 'queued',
  requested_by       text NOT NULL,
  scope_snapshot     jsonb NOT NULL DEFAULT '{}'::jsonb,  -- targets the agent re-derives & re-gates
  roe_level          int  NOT NULL DEFAULT 0,
  run_exploit        boolean NOT NULL DEFAULT false,      -- exploitation stage (still RoE-gated on the agent)
  agent_id           text,                                -- which active-plane agent claimed it
  paused_reason      text,                                -- set when status='paused_approval' (e.g. a critical finding)
  pending_finding_id uuid,                                -- the finding awaiting an operator go/no-go
  stats              jsonb NOT NULL DEFAULT '{}'::jsonb,  -- {allowed, denied, observations, findings, ...}
  error              text,
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  started_at         timestamptz,
  finished_at        timestamptz
);

CREATE INDEX IF NOT EXISTS engagement_jobs_eng_idx    ON engagement_jobs (engagement_id, created_at DESC);
CREATE INDEX IF NOT EXISTS engagement_jobs_status_idx ON engagement_jobs (status, created_at);
CREATE INDEX IF NOT EXISTS engagement_jobs_org_idx    ON engagement_jobs (organization_id);

GRANT SELECT, INSERT, UPDATE ON engagement_jobs TO recon_app;

-- RLS: org-scoped like assets. Operator-only access is enforced at the API layer
-- (require_operator); RLS is the tenant backstop so one org can never see/queue
-- another org's jobs even with a crafted request.
ALTER TABLE engagement_jobs ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_tenant ON engagement_jobs;
CREATE POLICY p_tenant ON engagement_jobs FOR ALL
  USING (organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid)
  WITH CHECK (organization_id = NULLIF(current_setting('app.current_org', true), '')::uuid);

-- =============================================================================
-- End migration 010.
-- =============================================================================
