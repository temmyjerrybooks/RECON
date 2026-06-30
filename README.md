# Recon Platform — authorization-gated assessment

An authorization-gated cybersecurity assessment platform. Its core value is a
living, temporal model of *approved* attack surface. Nothing active runs without
passing the authorization gate.

## Built so far

### `db/001_core_schema.sql` — foundation (migration 001)
- **Control plane**: `organizations → engagements → authorization_sources →
  scope_records → scope_targets`. Every authorization source (client letter,
  bounty policy, VDP) normalizes into one canonical scope shape.
- **Asset graph**: append-only observation model. `assets` / `asset_edges` hold
  derived current state; `asset_observations` is the immutable spine (one row per
  "saw asset X via source S at time T"). Diffing, audit history, and multi-source
  confidence merging all fall out of this.
- **Audit log**: append-only, with a DB trigger that rejects UPDATE/DELETE.
- **Enforcement**: `is_in_scope(engagement_id, target)` — the SQL chokepoint.
  Fails closed; exclusions always win; respects engagement + testing windows.

### `scope_engine/` — the application-layer gate
The piece every active capability calls before touching a target.
- `models.py` — canonical `ScopeRecord` / `ScopeTarget` / `TimeWindow` / `Decision`.
- `matching.py` — target matching (exact, domain-suffix, IP, CIDR, URL-glob,
  regex). **Fails closed** on any malformed input.
- `enforcement.py` — `is_in_scope()` and `authorize_active_test()`. Exclusions
  win; inactive scope, expired window, or no-inclusion-match all deny.
- `adapters/` — one parser per source, all producing the same `ScopeRecord`:
  - `client_letter.py` — structured authorization form (operator transcribes the
    signed letter; we don't NLP-parse legal prose for an enforcement boundary).
  - `bounty_policy.py` — HackerOne/Bugcrowd-style machine-readable scope;
    `eligible: false` entries become exclusions.

### `asset_graph/` — append-only write path (Phase 1)
Turns raw collector output into the living, temporal asset model.
- `models.py` — `Observation` / `EdgeObservation` (collector input) vs `Asset` /
  `Edge` (derived current state). Collectors only ever emit observations.
- `canonicalize.py` — stable per-kind dedup keys; reuses the scope engine's
  `hostname_of` so graph and gate agree on host identity. Bad input fails loud.
- `confidence.py` — multi-source confidence merge via probabilistic OR (distinct
  sources corroborate; result never drops below the strongest single source) and
  a recursive attribute-bag merge.
- `store.py` — `AssetStore` interface with an in-memory backend (tests) and a
  lazy `PostgresAssetStore` over schema 001. Rollup logic lives in the writer, so
  backends can't diverge.
- `ingest.py` — `AssetGraphWriter.upsert_observation` / `upsert_edge`: dedup,
  append the immutable observation, recompute rollups. Idempotent on assets/edges.

## Safety model (why this is the first thing built)
1. Application layer (`scope_engine`) checks scope before any active action.
2. Database layer (`is_in_scope` + audit trigger) enforces independently.
3. (Later) network layer: active workers' egress is allowlisted to scope.
Defense in depth — a bug in one layer can't produce unauthorized traffic.

## Run the tests
```bash
cd recon_platform
pip install -r requirements-dev.txt   # or: pip install pytest pytest-asyncio
python -m pytest                       # 52 passing, 1 skipped (Postgres integration)
```
The Postgres integration test runs only when `RECON_TEST_DATABASE_URL` points at
a database with `db/001_core_schema.sql` applied (it rolls back, leaving no trace).

## Next build steps (in order)
1. ✅ Asset-graph write path (`asset_graph/`) — done.
2. Passive recon engine (`recon/passive/`, CT logs first), feeding that write path.
3. Diff/monitoring loop over the observation history.

See `PROGRESS.md` for the full phase log.
