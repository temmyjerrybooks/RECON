-- =============================================================================
-- Migration 007 — Reports: body/summary/counts + operator reproduction (Phase 8).
-- =============================================================================
-- Additive only (CLAUDE.md §6). The portal's existing report columns
-- (code, title, format, finding_count, document_uri, generated_at) are untouched;
-- we add the rendered body + summary + severity breakdown, and a dedupe_key so a
-- regenerated report upserts in place. Findings gain an operator-authored
-- `reproduction` field (rendered into the report — never auto-generated).
-- =============================================================================

ALTER TABLE reports ADD COLUMN IF NOT EXISTS body            text;
ALTER TABLE reports ADD COLUMN IF NOT EXISTS summary         text;
ALTER TABLE reports ADD COLUMN IF NOT EXISTS severity_counts jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE reports ADD COLUMN IF NOT EXISTS dedupe_key      text;

CREATE UNIQUE INDEX IF NOT EXISTS reports_dedupe_idx
  ON reports (engagement_id, dedupe_key)
  WHERE dedupe_key IS NOT NULL;

-- Operator-authored reproduction steps, rendered verbatim into the report.
ALTER TABLE findings ADD COLUMN IF NOT EXISTS reproduction text;

-- =============================================================================
-- End migration 007.
-- =============================================================================
