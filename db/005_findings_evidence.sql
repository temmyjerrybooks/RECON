-- =============================================================================
-- Migration 005 — Findings: evidence + validation for Phase-6 exploitation.
-- =============================================================================
-- `findings` was pulled forward (minimal) in migration 002. Per CLAUDE.md §6
-- "EXTEND, don't rewrite": additive nullable/defaulted columns only. The portal's
-- existing columns (code, severity, title, asset, status, found_at) and the
-- lifecycle status values are untouched and still populated.
--
-- Phase 6 writes ONLY validated, evidence-backed findings (a confirmed exploit),
-- idempotently on (engagement_id, dedupe_key) so re-runs refresh in place instead
-- of stacking duplicate rows. A partial UNIQUE index is the upsert target.
-- =============================================================================

ALTER TABLE findings ADD COLUMN IF NOT EXISTS evidence   jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS module     text;        -- provenance: which module validated it
ALTER TABLE findings ADD COLUMN IF NOT EXISTS validated  boolean NOT NULL DEFAULT false;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS dedupe_key text;

CREATE UNIQUE INDEX IF NOT EXISTS findings_dedupe_idx
  ON findings (engagement_id, dedupe_key)
  WHERE dedupe_key IS NOT NULL;

-- =============================================================================
-- End migration 005.
-- =============================================================================
