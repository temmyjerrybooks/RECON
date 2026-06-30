-- =============================================================================
-- Migration 008 — Align the DB scope matcher with the application gate (Phase 9).
-- =============================================================================
-- The application-layer matcher (scope_engine/matching.py) accepts a domain_suffix
-- pattern written EITHER as "*.example.com" OR "example.com" — it strips a leading
-- "*." before matching. The original SQL target_matches() in db/001 did NOT strip
-- it, so a scope target stored as "*.example.com" (the natural form an operator
-- transcribes, and what the seed + adapters produce) matched NOTHING in the DB
-- backstop:  target_matches('*.acme.com','domain_suffix','api.acme.com') = false.
--
-- That is a divergence between the two §1 enforcement layers: the app gate would
-- ALLOW api.acme.com (correctly, it's authorized) while the DB is_in_scope() — the
-- chokepoint the orchestrator is told it MUST call — would DENY it. We bring the DB
-- into agreement with the documented app-layer behavior. This is additive
-- (CREATE OR REPLACE; the locked db/001 file is untouched) and only ever makes the
-- matcher AGREE with the authorized intent — exclusions still win, junk still fails
-- closed, every other match kind is byte-for-byte the original behavior.
-- =============================================================================

CREATE OR REPLACE FUNCTION target_matches(p_pattern text, p_match match_kind, p_target text)
RETURNS boolean LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
  v_pat text := lower(p_pattern);
BEGIN
  -- domain_suffix may be written "*.example.com" or "example.com"; normalize the
  -- wildcard form to the bare apex so this backstop agrees with scope_engine.
  IF p_match = 'domain_suffix' AND v_pat LIKE '*.%' THEN
    v_pat := substring(v_pat FROM 3);
  END IF;
  RETURN CASE p_match
    WHEN 'exact'         THEN lower(p_target) = v_pat
    WHEN 'domain_suffix' THEN lower(p_target) = v_pat
                              OR lower(p_target) LIKE '%.' || v_pat
    WHEN 'ip_address'    THEN p_target = p_pattern
    WHEN 'cidr'          THEN (p_target)::inet <<= (p_pattern)::inet
    WHEN 'url_glob'      THEN lower(p_target) LIKE
                              replace(replace(v_pat,'%','\%'),'*','%')
    WHEN 'regex'         THEN p_target ~ p_pattern
    ELSE false
  END;
EXCEPTION WHEN others THEN
  -- A malformed pattern must FAIL CLOSED (deny), never accidentally allow.
  RETURN false;
END;
$$;

-- =============================================================================
-- End migration 008.
-- =============================================================================
