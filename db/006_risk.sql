-- =============================================================================
-- Migration 006 — Risk scoring on findings (Phase 7).
-- =============================================================================
-- Additive only (CLAUDE.md §6): the risk layer scores + dedupes existing findings
-- and writes the result back. The portal's existing finding columns and lifecycle
-- status values are untouched.
--   risk_score / risk_band / risk_rationale — reproducible, explained score
--   risk_key                                — canonical "<issue>@<host>" dedup id
--   occurrences                             — size of the deduped group
-- =============================================================================

ALTER TABLE findings ADD COLUMN IF NOT EXISTS risk_score     int;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS risk_band      text;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS risk_rationale text;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS risk_key       text;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS occurrences    int NOT NULL DEFAULT 1;

CREATE INDEX IF NOT EXISTS findings_risk_idx
  ON findings (engagement_id, risk_score DESC NULLS LAST);

-- =============================================================================
-- End migration 006.
-- =============================================================================
