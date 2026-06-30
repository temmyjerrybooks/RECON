-- Post-migration grants for the RLS-subject role `recon_app` (no secrets here).
-- Migration 002 granted recon_app on the tables that existed THEN; migrations
-- 003-008 added more (collection_runs, etc.). Re-assert the grants across ALL
-- current tables + default privileges, then RE-REVOKE update on audit_log so it
-- stays append-only (the blanket grant would otherwise re-grant it).
GRANT USAGE ON SCHEMA public TO recon_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO recon_app;
GRANT SELECT, USAGE ON ALL SEQUENCES IN SCHEMA public TO recon_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO recon_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE ON TABLES TO recon_app;

-- audit_log: append + read only (UPDATE/DELETE also blocked by the 001 trigger).
REVOKE UPDATE ON audit_log FROM recon_app;
