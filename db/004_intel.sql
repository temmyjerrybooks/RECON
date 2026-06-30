-- =============================================================================
-- Migration 004 — Intel: enrich triage_signals for scoring/correlation (Phase 4).
-- =============================================================================
-- triage_signals was pulled forward (minimal) in migration 002 to back the portal
-- Triage queue. Per CLAUDE.md §6 "EXTEND, don't rewrite": every addition here is
-- ADDITIVE — new nullable/defaulted columns only. The portal's existing columns
-- (signal, severity_class, headline, rationale, asset, status) are untouched and
-- still populated; explicit-column reads keep working.
--
-- The intel scorer is reproducible and idempotent: it UPSERTS on
-- (organization_id, dedupe_key) so re-scoring updates a signal in place instead of
-- stacking duplicate rows. A partial UNIQUE index gives that upsert its target.
-- =============================================================================

ALTER TABLE triage_signals ADD COLUMN IF NOT EXISTS signal_kind text;        -- e.g. 'fresh_surface','reappeared','cve_hypothesis'
ALTER TABLE triage_signals ADD COLUMN IF NOT EXISTS confidence   numeric;     -- hypothesis confidence (CVE-from-banner); NULL for direct signals
ALTER TABLE triage_signals ADD COLUMN IF NOT EXISTS evidence     jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE triage_signals ADD COLUMN IF NOT EXISTS asset_id     uuid REFERENCES assets(id);
ALTER TABLE triage_signals ADD COLUMN IF NOT EXISTS dedupe_key   text;        -- stable identity for idempotent re-scoring

-- Idempotent upsert target. Partial so legacy/manual rows without a dedupe_key are
-- unaffected (they simply don't participate in upsert dedup).
CREATE UNIQUE INDEX IF NOT EXISTS triage_dedupe_idx
  ON triage_signals (organization_id, dedupe_key)
  WHERE dedupe_key IS NOT NULL;

-- =============================================================================
-- End migration 004.
-- =============================================================================
