# PROGRESS

Phase-by-phase build log. Each phase ends with tests passing and a stop for
review (per CLAUDE.md §10).

## Legend
- ✅ done & tested · 🚧 in progress · ⬜ not started

---

## Foundation (pre-existing, locked) ✅
- `db/001_core_schema.sql` — control plane, append-only asset graph, audit log,
  `is_in_scope()` SQL chokepoint + append-only audit trigger.
- `scope_engine/` — canonical `ScopeRecord`, fail-closed matching, enforcement,
  `ClientLetterAdapter` + `BountyPolicyAdapter`. 20 tests.

## Phase 1 — Asset-graph write path (`asset_graph/`) ✅
**Built**
- `models.py` — input types (`Observation`, `EdgeObservation`) vs derived state
  (`Asset`, `Edge`); `AssetKind`/`EdgeKind` mirror the SQL enums. Input/state
  split keeps the append-only invariant honest (collectors only emit observations).
- `canonicalize.py` — per-kind stable dedup keys (host/IP/CIDR/host:port/service/
  endpoint-URL/cert-fingerprint/technology/…). Reuses `scope_engine.matching.
  hostname_of` so the graph and the scope gate agree on what a host *is*. Bad
  input raises `CanonicalizationError` (no junk rows).
- `confidence.py` — **confidence merge rule** (documented): each distinct source
  is an independent witness voting with its *latest* observation; votes combine by
  probabilistic OR `1 − Π(1 − cₛ)`. Corroboration raises confidence, result is in
  `[max(cₛ)..1]`, order-independent, idempotent per source. Plus `merge_attributes`
  (recursive dict merge, newer wins, never drops a prior key).
- `store.py` — narrow `AssetStore` interface; `InMemoryAssetStore` (tests) +
  `PostgresAssetStore` (asyncpg over schema 001, **lazy-imported** so the package
  loads without asyncpg). All rollup *logic* lives in the writer, not the store,
  so the two backends can't diverge on semantics.
- `ingest.py` — `AssetGraphWriter.upsert_observation` / `upsert_edge`: canonicalize
  → find-or-create one asset → append immutable observation → recompute derived
  rollups (merged confidence, merged attributes, `first_seen`=min, `last_seen`=max,
  `is_live`). Correct under out-of-order / backfilled observations.

**Acceptance (met)** — same asset from two sources ⇒ ONE asset row, TWO
observation rows, merged confidence (0.6⊕0.6 = 0.84); dedup across shapes;
idempotent re-ingest (no duplicate assets/edges); edge creation + endpoint
materialization.

**Tests** — `tests/asset_graph/` : `test_canonicalize.py`, `test_confidence.py`,
`test_ingest.py`, `test_postgres_store.py` (integration, skips without
`RECON_TEST_DATABASE_URL`+asyncpg). **Suite: 52 passed, 1 skipped.**

**Notes / follow-ups**
- `is_live` on ingest is always true (fresh observation). The Phase-3 diff loop
  owns flipping stale assets to `is_live=false` and emitting REMOVED.
- ruff/black/mypy not run here (offline, not installed); code written to the
  `pyproject.toml` config. Run `pip install -r requirements-dev.txt` then
  `ruff check . && black --check . && mypy .` in a networked env.

---

## Phase 2 — Passive recon engine (`recon/passive/`) ✅
Continuous breadth from PUBLIC datasets, ZERO discovered-target contact. Feeds the
Phase-1 write path, so the verified Overview now shows real, growing data.

**Built**
- `recon/passive/base.py` — `Collector` ABC + `CollectionContext` (org, in-scope
  apex domains, engagement). `collect()` is an async generator of `Observation`s.
- `recon/passive/crtsh.py` — Certificate Transparency collector (crt.sh).
  fetch/parse split: `parse` is pure (fixture-testable offline); the only network
  call is to crt.sh for an in-scope apex — never a discovered host. Emits apex as
  DOMAIN, subs as SUBDOMAIN, with provenance (issuer, validity, crtsh id).
- `recon/passive/runner.py` — drives a collector through
  `AssetGraphWriter.upsert_observation` (dedup + rollups apply).
- `scripts/collect_ct.py` — ad-hoc/operator CT collection.

**Concurrency (Phase 1 writer hardened for parallel collectors)**
- `AssetStore.atomic_asset(asset_id)` — Postgres `SELECT … FOR UPDATE` in a tx;
  in-memory per-asset `asyncio.Lock`. The writer holds it around recompute+update,
  so two simultaneous observations of one asset can't lose a confidence/last_seen
  update. `find_or_create` already uses `ON CONFLICT` (never errors on the race).
- **Concurrency test** (`tests/asset_graph/test_concurrency_postgres.py`): two
  connections fire the same new asset at once → ONE asset row, TWO observations,
  merged confidence 0.84. Passes.

**Correlated-source confidence cap** (`asset_graph/confidence.py`)
- The OR-merge assumed independence; crt.sh/Censys/Shodan often surface the SAME
  CT-derived host. Sources now carry an ORIGIN (`SOURCE_ORIGINS`): within an
  origin only the strongest counts (max, no stacking); across origins, noisy-OR.
  `merge_source_confidences` is what the writer uses. Tested
  (crtsh+censys⇒0.6 capped; crtsh+shodan⇒0.84).

**Acceptance (met, verified live on this box)**
- Real crt.sh run for `example.com` → Overview "Assets tracked" 3→9, "New surface
  (7d)" 1→7; assets carry `via=certificate_transparency` + issuer (screenshot).
- Re-run idempotent: 0 new assets, observations accumulate (spine).
- Concurrency + correlated-confidence tests pass.
- Zero discovered-target contact test passes (only in-scope apex is fetched).
- **Full suite: 80 passed** (no skips — DB present).
## Phase 3 — Diff / monitoring loop (`monitoring/`) ✅
"First to know": detects NEW / CHANGED / REMOVED across runs and maintains
`is_live`. **Liveness is run-driven, not clock-driven** (the decided rule).

**Liveness rule (decided + implemented)**
- `is_live` only changes as the result of a collection run that **completed
  successfully**. A failed/aborted run changes nothing — a source outage can't
  fake a disappearance.
- Coverage = "a source that has observed this asset before." REMOVED fires only
  when, for every source that ever saw an asset, that source's latest *successful*
  covering run did not re-observe it. (One collector ⇒ CT's latest successful
  sweep missed it.)
- **The Phase-1 liveness seam is now closed:** the asset write path NO LONGER sets
  `is_live` (it only ever did "we just saw it = true"). `update_asset_rollup`
  dropped its `is_live` param; new assets start live at creation; the diff engine
  owns every transition. This was caught by the reappearance test (the writer was
  flipping assets back to live during ingest, defeating REAPPEARED).

**Built**
- `db/003_monitoring.sql` — `collection_runs` (the unit a diff pass reconciles),
  `asset_observations.run_id` (exact "did this run see it?"), `change_events.detail/
  run_id/asset_id`. RLS on collection_runs. All additive.
- `monitoring/models.py` — RunStatus/ChangeType/CollectionRun/ChangeEvent +
  **semantic-aware `material_diff`**: per-kind allowlist of material attributes;
  volatile keys (timestamps, crtsh_id, …) ignored; first-appearance (None→value)
  is enrichment, not a CHANGED.
- `monitoring/diff.py` — `DiffEngine.reconcile(run, observed)` → NEW / CHANGED /
  REAPPEARED / REMOVED with the run-driven liveness predicate.
- `monitoring/collect.py` — `collect_and_reconcile`: open run → ingest (stamp
  run_id) → finish run → reconcile. Failed collection finishes 'failed' and skips
  reconcile.
- `monitoring/scheduler.py` — testable `sweep_engagement` core + arq cron skeleton
  (lazy import; Redis wiring deferred to Phase-10 ops).
- Store gained run/diff primitives (create_run/finish_run, set_asset_live,
  record_change_event, assets_covered_by_source, recent_observations,
  observed_in_latest_successful_runs) on both backends.

**Acceptance (met, verified live)**
- New subdomain between two runs ⇒ exactly one NEW; re-run idempotent (no dup NEW).
- Successful sweep that misses a covered asset ⇒ REMOVED + `is_live=false`;
  **failed run removes nothing** (anti-flap test).
- CHANGED on a material attribute (banner version); volatile-only change ignored.
- REAPPEARED flips back to live.
- **Live demo:** ran two reconcile passes against the Acme engagement →
  `vpn.acme.com` went NEW then REMOVED, visible in the portal Changes feed
  ("just now") and `is_live=f` in the DB (screenshot).
- **Full suite: 91 passed** (Phase 1/2/3 + API; Postgres reconcile + concurrency
  exercised against the live DB).
## Phase 4 — Intel: scoring, correlation, triage (`intel/`) ✅
Turns the asset graph + change feed into a ranked, explainable operator triage
queue. **THE WALL (load-bearing): intel emits HYPOTHESES, never findings** — a
confirmed vuln only exists after Phase 6/7 validation. Guarded in code + tested.

**Queued source-modeling refinement (landed FIRST, before passive DNS)**
- `asset_graph/sources.py` — every source is PRESENCE-attesting (current-state:
  passive DNS, active probes — a miss attests ABSENCE) or HISTORICAL/append-only
  (CT/crt.sh, web archives — never "misses" what it once logged). Liveness is now
  the **exclusive province of presence-attesting sources**: only they drive a
  REMOVED (`diff.py` gates the block on `attests_presence(run.source)`) AND only
  they can veto one (`observed_in_latest_successful_runs` filters to the presence
  allowlist, both backends). Fail-safe default: unregistered source ⇒ HISTORICAL
  (an unmodeled source can never make authorized surface silently disappear).
- Without this, CT would be a permanent veto on REMOVED once passive DNS lands and
  the surface could only ever grow — an invisible failure. Tests: a historical-
  source miss does NOT remove; a presence-source miss REMOVES despite a historical
  source still "seeing" it. Phase-3 tests + demo moved to `passivedns`.

**Built (`intel/`)**
- `models.py` — `AssetView`/`ChangeView` (read-only projections, keep scorers
  pure), `ScoredSignal`, `SignalClass`, `classify(score)`.
- `signals.py` — **deterministic, explainable** scoring: freshness tiers, sensitive-
  keyword hostnames (token-match, not substring), exposed admin/login, new tech,
  cert anomalies. **REAPPEARED is its own HIGH-signal class** (scored via
  `score_change`, never folded into NEW). Same inputs ⇒ same score AND same reason
  string (fixed factor order, deterministic tie-breaks) — asserted.
- `feeds.py` — pluggable `CveFeed` + `FixtureCveFeed` + pure `version_matches`;
  tiny bundled public-CVE feed for the demo. No live-feed dependency in tests.
- `correlation.py` — group by shared certificate / technology / host; `correlate_cve`
  joins the feed against inventory tech ⇒ **hypothesis signals only** ("X may be
  affected by CVE-Y", with confidence + evidence + "HYPOTHESIS — confirm by
  validation").
- `triage.py` — `build_triage` (score + correlate ⇒ deduped, ranked), `TriageStore`
  (InMemory + Postgres). **Idempotent**: upsert on `(organization_id, dedupe_key)`,
  re-scoring updates in place and PRESERVES operator-set `status` (no queue churn).
- `db/004_intel.sql` — EXTENDS `triage_signals` additively (signal_kind, confidence,
  evidence jsonb, asset_id, dedupe_key + partial unique index). Portal columns
  untouched and still populated.
- API `/api/triage` enriched additively (signal_kind/confidence/status/at/evidence);
  operator-only + RLS unchanged. Portal **Triage view** (replaces the stub) wired to
  it, ranked, with the WALL stated in the header and CVE rows tagged as hypotheses.
- `scripts/score_intel.py` — score a live engagement on demand (worker step later).

**Code-split** — recharts is now its own vendor chunk + the chart views are lazy-
loaded (`App.tsx`). `vite build` emits **no chunk-size warning** (largest chunk
recharts 393.79 kB < 500 kB; initial bundle ~23 kB).

**Acceptance (met; verified live on this box)**
- `scripts/score_intel.py` against live data → 10 ranked signals; portal Triage shows
  them ranked with explainable reasons (screenshot `triage_view.png`). Top row is a
  **CVE HYPOTHESIS** crit-89 "gitlab 16.8.1 may be affected by CVE-2024-0402"
  (conf 0.45, evidence attached) — wall wording visible in the UI.
- Scorer determinism test passes (same inputs ⇒ same score + reason).
- THE WALL asserted: no code path in `intel/` writes a finding; package exposes no
  finding constructor.
- REAPPEARED scores HIGH; CVE-join signals are hypotheses with evidence + confidence.
- Source-attestation refinement test passes (presence miss ⇒ REMOVED despite
  historical sight; historical miss ⇒ no REMOVED).
- Triage tenant-isolated: client → 403 (operator-only); operator sees only its own
  org's signals under RLS (`test_triage_isolation.py`). Re-scoring idempotent (no
  churn, status preserved) — proven in-memory AND on real Postgres.
- **Full suite: 115 passed** (91 at end of Phase 3 → +24). Frontend vitest 2 passed;
  `tsc` clean; `vite build` warning-free.

**Follow-ups** — CVE hypotheses render live once a version banner is in inventory
(Phase 5 active recon supplies it; the demo stamps one banner on the seed service to
exercise the path end-to-end). Triage status mutation (operator dismiss/investigate
from the UI) deferred — read-only ranked queue this phase.

## Phase 5 — Active recon (`recon/active/`) ✅ ⚠ gated
The FIRST phase that CONTACTS targets. Built as the **gated execution chassis**
Phase 6 exploitation reuses unchanged: per-target authorization, rate-limit, run,
observe, audit. Aggressive inside scope; airtight at the line. Mockable executor —
no scanner binary touches anything on the offline dev box.

**Gate hardened FIRST (adversarial pass before crossing the line)**
- `tests/test_gate_adversarial.py` actively tries to BYPASS the scope gate (look-alike
  hosts, suffix tricks, userinfo spoof, unanchored-regex widening, glob path-jumps,
  malformed patterns, dead windows). **It caught a real bypass:** `evil.com#api.acme.com`
  was ALLOWED because `hostname_of` didn't strip a `#`-fragment without a scheme,
  leaving the in-scope domain as a string suffix. Fixed in `scope_engine/matching.py`:
  strip path/query/fragment even without a scheme + a hostname-charset guard.
- **Include-strict / exclude-loose** (`matching.py` + `enforcement.py`): INCLUDE matches
  are now anchored — regex inclusions use `re.fullmatch`, glob inclusions forbid `*`
  crossing `/` — so an inclusion can't silently widen scope to a look-alike. EXCLUDE
  matches stay loose (over-excluding only ever denies more = fail safe).

**Built (`recon/active/`, `audit/`)**
- `executor.py` — narrow `Executor` seam: `SubprocessExecutor` (real, ACTIVE PLANE
  ONLY) + `FixtureExecutor` (deterministic, records argv AND stdin, `contacted()`
  proves whether a target was handed to a tool by ANY channel).
- `ratelimit.py` — async-safe token-bucket `RateLimiter` (injected clock → math
  tested without sleeps) honoring the RoE's req/min; `NullRateLimiter` for uncapped.
- `base.py` — `ActiveTool` contract, fetch/parse split: `build_invocation(targets)`
  (argv + optional stdin; NO scope decisions) and pure `parse(result)`. `spec.source`
  must be PRESENCE in `asset_graph.sources`; `spec.test_type` is gated.
- `runner.py` — **`GatedActiveRunner`**: for each candidate, `authorize_active_test`
  (exclusions win, fail closed) → DENY drops + audits, never contacts → ALLOW takes a
  rate-limit token + audits. ONLY the authorized set reaches the tool; output is parsed
  → written as observations (presence source) → result audited. Bad/timed-out run ⇒
  zero observations (fail closed), still audited.
- `dnsx.py` — `DnsxTool` (projectdiscovery): hosts on stdin, `-json`, pure parse →
  resolved_ip/cname/dns_status observations (resolved_ip is MATERIAL → drives CHANGED).
- `audit/sink.py` — `AuditSink` (+ InMemory + `PostgresAuditSink`): append-only writer
  over `audit_log`; never logs secrets.

**Acceptance (met, verified offline + against real Postgres)**
- Out-of-scope / out-of-window / disallowed-test-type target ⇒ **never contacted**
  (asserted via argv+stdin) and an audited **DENY**; out-of-window ⇒ tool never runs.
- In-scope target ⇒ contacted, **enriched into the asset graph** (resolved_ip) and
  audited **ALLOW**.
- **Exclusion carve-out**: a host excluded from an otherwise-included surface is
  denied and never contacted.
- Rate-limit tokens spent **only** on authorized targets.
- **Audit is append-only end-to-end** (`test_audit_postgres.py`): the 001 trigger
  blocks UPDATE *and* DELETE even for a superuser (proven in a rolled-back tx).
- **Full suite: 161 passed** (115 → +46: 16 active-recon + ~24 adversarial-gate +
  audit-append-only + isolation). No skips.

**Boundary (honest):** real tool execution is an ACTIVE-PLANE deployment concern
(separate box, attributable egress, AUP). This phase verifies everything that can be
verified WITHOUT contacting a real target — the gate, the chassis, audit immutability.
**Follow-ups:** wire the runner into the Phase-3 run/reconcile lifecycle so active
recon also drives liveness/REMOVED (source is already PRESENCE-tagged); add httpx/naabu/
nmap tools on the same chassis; active-plane IaC (egress allowlist as network backstop).

## Phase 6 — Active-testing & exploitation orchestration (`testing/`) ✅ ⚠ RoE-gated
The lethal core: autonomous, RoE-driven exploitation across the in-scope surface
with NO per-action human approval — and the §1.C hard limits enforced IN CODE.
Builds straight on the Phase-5 chassis (executor seam, rate limiter, audit sink).

**RoE — the potency dial, executable (`testing/roe.py`)**
- `TestIntensity` (SAFE<INTRUSIVE<DESTRUCTIVE) + `Capability` (EXPLOITATION /
  PERSISTENCE / LATERAL_MOVEMENT) — explicit opt-ins. `from_level(0..4)`: exploitation
  at 3, DESTRUCTIVE only at 4 (signing for L4 IS the destructive opt-in); persistence/
  lateral NEVER granted by level — always a separate explicit opt-in (they leave a
  footprint). **There is no self-propagation capability — worms are not representable.**

**The gate (`testing/authz.py`)** — `authorize_test_action(scope, roe, target, module)`:
no scope OR no RoE ⇒ deny everything (fail closed); target must be in scope (exclusions
win, window enforced); RoE must permit the test type, the intensity (DESTRUCTIVE needs
opt-in), and every required capability. Layered on the Phase-5 scope gate.

**Modules + orchestrator (`testing/`)**
- `base.ModuleSpec` declares intensity + capabilities + `requires_cleanup`; a
  persistence/lateral module that isn't removable **raises at construction** (§1.C).
- `modules/nuclei.py` — `NucleiModule` (the proof-of-exploitability engine: a template
  MATCH is the validation). Presets: `nuclei_exposures()` (SAFE) and `nuclei_exploits()`
  (INTRUSIVE + EXPLOITATION-gated). Rate cap passed through (`-rate-limit`).
- `orchestrator.ExploitOrchestrator` — per-(module,target) gate → only the authorized
  batch reaches the tool (efficient: one bulk invocation) → CONFIRMED candidates become
  findings (leads do NOT — THE WALL) → evidence redacted of secrets → every allow/deny/
  run/finding audited.
- `models.redact_evidence` scrubs auth headers/cookies/tokens + caps size (§1.C).
- `findings_store` (InMemory + Postgres) + `db/005_findings_evidence.sql` (additive:
  evidence/module/validated/dedupe_key + partial unique index). Idempotent upsert on
  (engagement_id, dedupe_key); preserves operator lifecycle `status`.

**Acceptance (met; verified offline + live on the recon DB)**
- Out-of-scope / RoE-disallowed (destructive without opt-in, missing exploitation cap,
  bad test type, out-of-window) ⇒ refused, audited DENY, tool **never run**, NO finding.
- No authorization record (no RoE) ⇒ every action denied.
- In-scope + RoE-permitted exploitation ⇒ a **validated finding with evidence** and a
  full audit trail (gate-allow + run + finding).
- A non-confirmed candidate is **never** written as a finding.
- `requires_cleanup` enforced; no self-propagation capability exists (asserted).
- Re-runs idempotent (no duplicate findings); rate tokens spent only on authorized.
- **Live demo (`scripts/exploit_demo.py`)** against the Acme engagement (real gate +
  RoE + nuclei parser + Postgres finding/audit sinks; only the subprocess faked):
  3 targets → `payments.acme.com` DENIED by exclusion, 2 allowed → 1 **Critical**
  validated finding `F-2026-21D19E` "GitLab path traversal" written; audit trail shows
  gate allow×2 / deny×1 / run / finding; stored evidence had the `Authorization: Bearer …`
  header **[REDACTED]** in the DB.
- **Full suite: 185 passed** (161 → +24). No skips.

**Boundary (honest):** real nuclei/sqlmap/Metasploit execution against real targets is
an ACTIVE-PLANE deploy concern (binary + authorized target + AUP). Everything verifiable
without contacting a real target is verified. **Follow-ups:** sqlmap + Metasploit modules
on the same contract; persistence/lateral modules with real cleanup hooks; feed validated
findings into Phase-7 risk scoring; wire the portal Findings view (Phase 9 remainder).

## Phase 7 — Risk scoring (`risk/`) ✅
Turns Phase-6 validated findings into ranked, deduped, EXPLAINED risks. Pure analysis
(reads findings + asset context; contacts nothing, no gate) — same reproducible/
explainable discipline as the intel scorer.

**Built (`risk/`)**
- `models.py` — `FindingView` (read-only projection incl. asset exposure context),
  `RiskScore`, `RiskItem` (a deduped risk), `RiskBand` + `band_of`. Reuses the one
  `Severity` enum from `testing`.
- `scoring.py` — `score_finding`: **severity × exposure × asset-importance**, fixed
  factor order, deterministic rationale. Severity is the dominant term; not-live
  lowers (−28), recently-exposed raises (+6), sensitive-keyword host (reuses
  `intel.SENSITIVE_KEYWORDS`) and an exposed auth surface raise. Same inputs ⇒ same
  score AND same reason string (asserted).
- `dedup.py` — canonical `risk_key = "<issue>@<host>"` (CVE from evidence/title else
  title slug; `hostname_of(asset)` so port/path/scheme differences collapse).
  `group_risks` keeps the highest-scoring representative, counts occurrences, records
  every subsumed code.
- `lifecycle.py` — the finding state machine (open→triaged→validated→reported→
  resolved, + regression reopen) with a deterministic `can_transition` validator.
- `engine.py` — `RiskEngine.assess` (rank+dedupe) / `assess_and_persist` (writes each
  finding's score + its group's risk_key/occurrences back, idempotent); `RiskStore`
  (InMemory + Postgres). `db/006_risk.sql` extends findings additively (risk_score/
  band/rationale/risk_key/occurrences + a risk-ranked index).

**Acceptance (met; verified offline + live on recon)**
- Equivalent findings dedup: same CVE on the same host via different URLs/ports ⇒ ONE
  risk, occurrences counted, codes preserved; different host ⇒ separate.
- Scores reproducible + explained (determinism test); severity dominates; exposure +
  importance modulate (not-live lowers, fresh/sensitive/auth raise).
- Lifecycle transitions validated (legal allowed, illegal rejected).
- Postgres persistence idempotent (`test_risk_postgres.py`).
- **Live demo (`scripts/score_risk.py`)** scored the 5 Acme findings → the Phase-6
  exploit finding `F-2026-21D19E` (GitLab path traversal) ranks **crit 98**; a Low
  verbose-header finding lifts to med-33 via fresh + sensitive-asset; risk_* persisted
  so the portal can rank by it.
- **Full suite: 206 passed** (185 → +21). No skips.

**Follow-ups:** wire the portal Findings view to read risk_score/band/occurrences
(Phase 9 remainder); feed ranked risks into Phase-8 report generation.

## Phase 8 — Reporting & remediation (`reporting/`) ✅
Turns risk-scored findings into the client/program-ready DELIVERABLE — a defensible
Markdown report (PDF optional). Pure rendering; reads findings, contacts nothing.

**Built (`reporting/`)**
- `models.py` — `ReportContext`, `ReportFinding` (carries OPERATOR-AUTHORED
  `reproduction`), `Report`, `ReportFormat`.
- `remediation.py` — per-issue-type classifier (sqli / path_traversal / rce / xss /
  exposed_auth / weak_tls / info_disclosure / default_login → generic) + ORIGINAL,
  concise guidance with EXACTLY ONE reference per source (copyright-safe; a test
  enforces the length cap + no embedded URLs).
- `render.py` — deterministic Markdown: authorization header (the legal framing) →
  executive summary (severity counts + top risks) → findings ranked by risk, each
  with redacted evidence, the operator's reproduction (or a placeholder — **never
  auto-generated exploit steps**), remediation + reference, and audit references →
  methodology/authorization footer.
- `generate.py` — `ReportGenerator.build` (deterministic, stable report code) +
  `ReportStore` (InMemory + Postgres, idempotent on (engagement_id, dedupe_key)) +
  optional `render_pdf` (lazy-imports markdown+weasyprint; Markdown always works).
- `db/007_reports.sql` — additive: reports `body/summary/severity_counts/dedupe_key`
  + a partial unique index; findings `reproduction` (operator prose). Portal columns
  untouched.

**Acceptance (met; verified offline + live on recon)**
- A report renders from findings with evidence + reproducible steps **the operator
  wrote** (not auto-generated); missing repro → an explicit placeholder, never a
  synthesized exploit.
- Remediation guidance per finding type; one reference per source, no copyrighted
  blocks (guard test).
- Deterministic render; severity counts; ranked by risk; Postgres save idempotent.
- **Live demo (`scripts/report_demo.py`)** generated `R-2026-9EB66F` for Acme from the
  validated findings → `acme_report.md`: authorization header w/ engagement + RoE +
  audit ref, exec summary, the crit-98 GitLab path-traversal finding with redacted
  `Authorization: [REDACTED]` evidence, the operator's 3-step reproduction, original
  path-traversal remediation + OWASP reference.
- **Full suite: 222 passed** (206 → +16). No skips.

**Follow-ups:** wire the portal Reports view to list/serve these (Phase 9 remainder);
Phase 10 ships report artifacts + audit offsite to R2 with object-lock; PDF rendering
enabled where weasyprint is installed.

## Phase 9 — API + multi-tenant portal (`api/`, `portal/`) ✅
Built in two passes: the Part-A slice (shell + auth bar + Overview), then the
remainder (every stub view wired + the scope POST). The whole built pipeline
(Phases 1–8) is now visible and operable in the portal, RLS-isolated per tenant.

### Remainder (this session) — every view live + the scope POST
**Backend (`api/`)** — five new routers, all RLS-scoped, mirrored in `schemas.py`:
- `assets` — `GET /api/assets` (provenance = distinct observation sources; filters:
  kind/live/q) + `GET /api/assets/{id}/observations` (the drawer's history; cross-
  tenant id ⇒ 404).
- `findings` — `GET /api/findings` (risk-ranked; evidence already redacted at write,
  so safe to return; THE WALL: validated findings only).
- `reports` — `GET /api/reports` (list) + `GET /api/reports/{id}` (rendered Markdown
  body for preview/download).
- `audit` — `GET /api/audit` (operator-only: `require_operator` AND the 002 RLS read
  policy; the 001 trigger guarantees the rows were never mutated).
- **scope POST** — `POST /api/engagements/{id}/scope` (operator-only). A client-letter
  form or bounty policy → the matching adapter → canonical `ScopeRecord` →
  `scope_persist.persist_scope` writes `authorization_sources` + `scope_records` +
  `scope_targets` (replacing the prior active scope, one transaction). The engagement
  is taken from the URL, never the body. The scope change is itself **audited**
  (`scope.update`, operator as actor) — §1.C, a consequential authorization decision.

**Frontend (`portal/`)** — six real views replace the stubs (Assets + observation
drawer, Changes feed, Findings + evidence/repro drawer, Reports + body drawer with
Markdown download, Audit table with allow/deny tags, Engagements + the **Set-scope
drawer** that POSTs the form). Shared `Drawer` primitive (scrim + Esc-close) and a
`.ta` form-field style added. All views lazy-loaded/code-split.

**Gate hardening (migration 008, additive `CREATE OR REPLACE`)** — caught a real
divergence between the two §1 enforcement layers: the app gate
(`scope_engine/matching.py`) strips a leading `*.` from a `domain_suffix` pattern,
but the SQL `target_matches()` in the locked db/001 did **not** — so a target stored
as `*.acme.com` (what operators transcribe + the seed/adapters produce) matched
NOTHING in the DB chokepoint: `is_in_scope()` would wrongly DENY `api.acme.com`
while the app gate ALLOWED it. `db/008` brings the DB into agreement (only ever
matches the authorized intent; exclusions still win; junk still fails closed; every
other match kind byte-for-byte unchanged). Verified: `*.acme.com`⇒`api.acme.com` t,
apex t, `evil-acme.com` f, `acme.com.evil.com` f.

**Acceptance (met; verified offline-logic + real Postgres + live on recon)**
- Tenant isolation across the NEW views (`tests/api/test_phase9_views.py`): a Globex
  client sees none of Acme's assets/findings/reports; a cross-tenant asset-drawer
  read ⇒ 404; audit is operator-only (client ⇒ 403).
- **Scope POST persists canonical targets that ENFORCE correctly** through the DB
  chokepoint `is_in_scope()`: in-scope ALLOW, excluded DENY (exclusions win),
  out-of-scope DENY — for BOTH a client letter and a bounty policy. Replaces the
  prior active scope (exactly one remains), is audited, is operator-only, fails
  closed cross-tenant (404), rejects an invalid form (422).
- **Live demo (`scripts/phase9_demo.py`)** against `recon` (real API stack, RLS,
  adapter, chokepoint): all read views return live data (5 assets / 5 findings /
  1 report / audit), the report body (2690 chars) serves, scope POST ⇒ 200
  (2 include / 1 exclude / RoE 3), and `is_in_scope` returns api.acme.com=True,
  203.0.113.42=True, payments.acme.com=False, evil.com=False; scope.update audited.
- **Full suite: 233 passed** (222 → +11). Portal: `tsc` clean, `vite build` clean
  (recharts chunk 393.79 kB < 500 kB, no warning), vitest 2 passed.

**Follow-ups:** session-cookie auth alongside dev bearer tokens; live search box;
triage/finding status mutation from the UI; PDF download where weasyprint installed.

---

### Part A (earlier slice) — app shell + auth bar + Overview
Started early at the operator's direction, from the approved `sentinel_console.jsx`
design reference. **Slice delivered: app shell + authorization-context bar +
Overview, wired to live endpoints**, plus the safety model.

**Frontend (`portal/`)** — Vite + React + TS.
- Design system lifted verbatim into `src/styles/theme.css` (tokens, type roles,
  every component). a11y additions only (focus-visible, reduced-motion, mobile rail).
- `src/lib/` typed `api` client + `useApi` (loading/error/abort), `types`, `palette`.
- `SessionContext` (principal + view role), `AppShell` (rail/nav/plane/topbar/role
  toggle), `AuthBar` (the signature — emerald authorized / locked states), `Overview`
  wired to all five endpoints with loading/empty/error. 7 views are navigable stubs.

**Backend (`api/`, `common/`, `db/002`)**
- `db/002_portal_support.sql` — `app_users` (token-hash auth), `findings`,
  `change_events`, `triage_signals`, `reports`, RoE columns on `engagements`, and
  **RLS** (ENABLE + FORCE) on every tenant table keyed off per-request GUCs
  (`app.current_org/role/engagement`); blank GUC ⇒ no rows (fail closed). Non-priv
  `recon_app` role is the RLS subject.
- `common/config.py` + `common/db.py` (asyncpg pool; `tenant_conn` sets ROLE+GUCs
  per request). `api/` — `security` (sha256 token), `deps` (`get_principal`,
  `require_operator`, `tenant_db`), routers `session`/`engagements`/`overview`,
  `main` (lifespan + CORS), `seed` demo.

**Acceptance / safety**
- `tests/api/test_authz.py` proves at the API directly: 401 unauth; client → 403 on
  operator routes (triage, engagement list); cross-tenant engagement read → 404;
  KPIs tenant-isolated (Globex client sees 0 of Acme's findings). Skips without
  `RECON_TEST_DATABASE_URL` + fastapi/httpx/asyncpg.
- `tests/api/test_format.py` — pure display helpers (runs here). **Suite now 56
  passed, 2 skipped.**

**VERIFIED on a networked box (Part A gate, 2026-06-19)** — Postgres 16 via Docker,
Python 3.13 venv (host 3.14 lacks pydantic-core/asyncpg wheels):
- migrations `001`+`002` apply clean; seed mints tokens.
- uvicorn boots; all Overview endpoints return correct live data; authorization
  proven by curl (client→operator 403, cross-tenant 404, Globex client
  `open_findings:0`, no-token 401).
- portal: `tsc --noEmit` clean, `vite build` clean, headless screenshot confirms
  visual parity (emerald auth bar + live KPIs/charts/feeds).
- **Full suite: 68 passed** (Phase-1 + asset-graph Postgres integration + API
  format/security + 7 authz incl. RLS-GUC-lifecycle). Frontend vitest 2 passed.

**Hardening (Part A step 3) added:**
- 3a RLS GUC lifecycle — `tenant_conn` uses `SET LOCAL ROLE` + `set_config(...,true)`
  (transaction-scoped), so a handler exception reverts all GUCs before the pooled
  connection is reused; test asserts no stale `app.current_org/role` on a size-1 pool.
- 3b token auth — bearer is now `"<token_id>.<secret>"`; lookup by public
  `token_id`, secret verified with `hmac.compare_digest` (constant-time). Seed
  tokens marked DEV-ONLY; seed refuses unless `RECON_ENVIRONMENT=dev`.
- 3c `useApi` latest-wins guard (monotonic request id) — a slow prior-context
  response is discarded even if it resolves after the switch; vitest proves it.

**Regression caught by actually running:** `PostgresAssetStore.update_asset_rollup`
was missing the `first_seen` parameter (hidden while asyncpg was absent). Fixed.

**Next:** build the remaining views (Engagements + RoE/scope drawer, Assets +
observation-history drawer, Changes, Triage, Findings, Reports, Audit) view by
view against their endpoints; add the scope POST (client-letter / bounty adapter →
`ScopeRecord` → persist); session-cookie auth alongside dev bearer tokens.
## Phase 10 — Audit offsite + hardening (`audit/`, ops) ✅
Offsite backup with WORM audit shipping, API rate limiting, secret-handling review,
and a production-config review. Priority-item check first (per the brief): the
offsite backup was **ABSENT** before this phase (only the append-only audit *writer*
existed; CLAUDE/PROGRESS referenced shipping only as the plan).

**Offsite backup + audit shipping (`audit/`, WORM)**
- `objectstore.py` — `ObjectStore` ABC + `S3ObjectStore` (Cloudflare R2 / Backblaze
  B2, S3-compatible) over an **injectable** httpx client. Hand-rolled **SigV4**
  (httpx + stdlib, no boto3) — KAT-verified against AWS's published vectors
  (signing-key KAT `c4afb1cc…` + aws4_testsuite `get-vanilla` `5fa00fa3…`). PUT sets
  **Object Lock COMPLIANCE** + `retain-until` (write-once: undeletable/unoverwritable
  until expiry, even by root). The store has NO delete method (write-only by design).
- `backup.py` — `run_backup`: `pg_dump` (custom format) of the whole DB **plus a
  dedicated `audit_log` export**, sha256 each artifact, write `manifest.json`, ship
  all three under Object Lock. A failed run **ALARMS** (logs `ALARM: backup FAILED`)
  and raises `BackupError` — never silently skips. DSN/keys never logged.
- `restore.py` — `verify_and_restore`: load manifest → download → **verify sha256
  vs manifest** (mismatch ⇒ loud `RestoreError`, never a silent half-restore) →
  `pg_restore` into a target DB. The TESTED restore path.
- `schedule.py` (`run_scheduled_backup` + nightly arq cron skeleton 03:17 UTC) +
  `scripts/backup_now.py` (OS-cron entrypoint; non-zero exit on failure so the timer
  alarms). Storage secrets come from Settings (env), never the repo.

**API rate limiting** — `api/ratelimit.py::RateLimitMiddleware`: token bucket keyed
by principal token-id (else client IP), `429` + `Retry-After`, health/OPTIONS exempt.
Wired in `main.py` INSIDE CORS so a 429 still carries CORS headers. Defaults
240/min, burst 60 (configurable; `per_minute=0` disables). In-process (Redis for
multi-worker — noted).

**Secret-handling review** — all secrets via pydantic-settings (`RECON_` env), no
non-empty secret defaults, `.env` git-ignored (+ new `.gitignore`), `.env.example`
documents every var. Tokens stored hashed (existing). Tests: secrets never logged by
a backup; secret config fields default empty; no AWS-key/private-key literals in the
non-test source tree.

**Prod-config review (`ops/PRODUCTION.md`)** — `RECON_ENVIRONMENT` seed gate;
`recon_app` least-privilege login role (non-superuser, RLS subject); CORS locked to
the portal origin; bucket Object-Lock setup; **write/PUT-only shipping credential**;
restore runbook. **Dependency pinning** verified (requirements `==`-pinned;
portal exact + `package-lock.json`).

**Acceptance (met; verified offline + real Postgres/docker + live on recon)**
- Priority-item check reported ABSENT before any code (above).
- Offsite shipping proven vs an **in-process S3-compatible mock** (no cloud): artifact
  uploaded, checksum matches, Object-Lock retain-until set, overwrite/delete of a
  locked object refused with 403, expired lock deletable, tamper ⇒ verify fails.
- **Restore PROVEN** (`test_backup_and_restore_roundtrip`, real `pg_dump`/`pg_restore`
  via docker): ship → verify → restore into a fresh DB → sentinel + `audit_log`
  present. **Live demo (`scripts/backup_demo.py`)** against `recon`: database.dump
  (71 431 B) + audit_log.dump (5 314 B) LOCKED until 2026-07-20; WORM delete ⇒ 403;
  checksums verified; restored DB = organizations 2 / findings 5 / audit_log 6.
- Failed backup raises + ALARMS (test); `backup_now.py` exits non-zero (verified).
- Rate-limit returns 429 + Retry-After under load, refills, per-caller isolated (tests).
- No secret in repo or logs (tests); deps pinned; prod-config documented.
- **Full suite: 248 passed** (233 → +15). Portal `tsc`+`vite build` clean, vitest 2.

**Follow-ups:** stream/multipart upload for large DBs (current path buffers bytes);
Redis-backed rate limiter for multi-worker; CI `pip-audit`/`npm audit` on a networked
runner; a docker-compose for the passive plane (§8 deployment).
