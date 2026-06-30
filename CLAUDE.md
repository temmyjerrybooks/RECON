# Build Prompt — Authorization-Gated Cybersecurity Assessment Platform

> Hand this to Claude Code as the project brief. It can live at the repo root as
> `CLAUDE.md` (persistent context) and/or be pasted as the opening instruction.
> Read it fully before writing code. Build in the phase order given. After each
> phase, run the tests and stop for review before starting the next.

---

## 0. Mission

Build a **continuous, authorization-gated cybersecurity assessment platform**.
Its core value is a *living, temporal model of approved attack surface* for
authorized penetration-testing clients and bug-bounty programs. The product is
breadth + memory + speed-to-know (continuous passive intelligence and change
detection over scope the operator is *authorized* to assess), plus automated,
aggressive active testing within that scope governed by per-engagement Rules of
Engagement.

Audience: a solo security professional bootstrapping a business. Optimize for
shipping a usable passive platform first; do not over-engineer (no Kubernetes,
no microservices, no premature abstraction).

---

## 1. OPERATING DOCTRINE — potent, automated, authorized  ← read this first, it shapes everything

This platform is a professional offensive-security weapon: aggressive,
continuous, and automated. Authorization is **not** a brake on capability — it is
the license that lets you deploy maximum aggression without legal exposure. Go as
hard as the engagement allows; just stay inside surface you're authorized to hit.
The rules below are what make this a sellable product and keep the operator out
of a courtroom — they are load-bearing, not training wheels.

### A. Authorization binding — the one hard line
- Active capability is bound to an **authorization record** (an engagement with a
  defined scope). Inside that scope, run at full power per the engagement's Rules
  of Engagement. Outside it, DENY.
- **Fail closed.** If scope or RoE can't be confirmed (error, missing record,
  expired window, malformed pattern), DENY. A bug must never act outside
  authorized scope.
- **Exclusions always win** over inclusions.

### B. Rules of Engagement (RoE) — the potency dial
Each engagement carries an RoE record the operator sets **once** (not per click):
permitted test types, aggressiveness level, intrusive/destructive opt-ins, rate
limits, windows, exclusions, allowed persistence. Within the RoE the platform
acts autonomously and continuously — no per-action human approval required.

- **Full automation within scope.** Automated discovery, scanning, vulnerability
  **validation**, **exploitation**, and **chaining** across the entire in-scope
  surface, driven by the RoE. This is the core capability, not an edge case.
- **Automated proof-of-exploitability is expected.** Don't just flag a vuln —
  safely confirm it's real, capture evidence, and report it. Undeniable findings
  are the product. Non-destructive confirmation is the default.
- **Integrate established offensive frameworks** as orchestrated, automated
  modules: nuclei (including exploit templates), Metasploit, sqlmap, ffuf,
  BloodHound, and similar. The platform schedules, gates, runs, and captures —
  it doesn't reinvent tooling.
- **Aggressiveness is a dial, fully unlockable.** Intrusive and
  potentially-disruptive tests, and destructive/DoS actions, are available when
  the engagement RoE explicitly authorizes them — off by default, on when signed
  for.

### C. Hard limits — what stays, and why it's in the operator's interest
- **Authorized scope only.** The platform must not be built to run against
  targets lacking an authorization record, nor to forge/bypass authorization.
  This is the line between a paid red-team engagement and a charge under the
  Nigerian Cybercrimes Act 2015 / CFAA. Keeping it is what makes the product
  sellable and the operator defensible.
- **No self-propagating code.** No worms or self-spreading payloads. Lateral
  movement and persistence are allowed **only where the RoE authorizes**, must be
  cleanly removable, and must be logged.
- **Destructive / denial-of-service actions require explicit RoE opt-in** (off by
  default). Running them without client sign-off is how you get sued by your own
  client.
- **Audit everything consequential, immutably.** Every scope decision (allow AND
  deny), every exploit/test launch, every report action. This log is the
  operator's *evidence that each action was authorized* — the legal shield, not
  bureaucracy.
- **Treat client data as crown jewels.** Findings are "how to break in" maps:
  tenant isolation, encryption at rest where available, least privilege, backups.
  Never log secrets or raw credentials.

If a request would remove the authorization binding, make the platform operate
without an authorization record, or add worm/self-spreading behavior: refuse and
surface it — those break the legal basis that makes every other capability usable.

---

## 2. Current state — DO NOT rebuild, EXTEND

Two foundational pieces already exist and are tested. Read and build on them.

- `db/001_core_schema.sql` — Postgres schema (control plane, append-only asset
  graph, audit log, and the `is_in_scope()` SQL enforcement function with an
  append-only audit trigger).
- `scope_engine/` — the application-layer gate (canonical `ScopeRecord` models,
  fail-closed target matching, `is_in_scope()` / `authorize_active_test()`, and
  `ClientLetterAdapter` + `BountyPolicyAdapter`). 20 passing pytest tests.

Treat these as the locked foundation. New code integrates with them.

---

## 3. Architecture

**Two planes, deployed separately:**

- **Passive plane** (always-on, safe to host anywhere): API + portal, Postgres,
  Redis, passive-recon workers, the diff/monitoring scheduler. Talks only to the
  operator, clients, and third-party public data sources. Never touches a target.
- **Active plane** (ephemeral, per-engagement, attributable egress): gated
  active-recon/active-test workers. Stood up for an engagement window, torn down
  after. Egress allowlisted to scope as a network-level backstop to the app gate.

**Authorization core** sits between them: the scope engine + DB `is_in_scope()`.
Active workers cannot act except through it.

---

## 4. Tech stack

- **Language**: Python 3.12, fully type-hinted. `ruff` + `black`, `mypy` clean.
- **API**: FastAPI + Pydantic v2 (async).
- **DB**: PostgreSQL 14+. Use `asyncpg`; migrations via Alembic (keep the
  existing raw-SQL migration as `001`, manage subsequent ones with Alembic).
  **Row-Level Security** for multi-tenant isolation (see §7).
- **Queue/workers**: Redis + `arq` (async) for the job queue and the scheduler.
- **HTTP client**: `httpx` (async), with per-scope rate limiting.
- **Testing**: `pytest` + `pytest-asyncio`; factory fixtures; aim for high
  coverage on the scope/enforcement/ingest paths specifically.
- **Containerization**: Docker + docker-compose for local dev and the Oracle VM.
- **Config**: pydantic-settings; secrets from env/secret store, never in repo.
- **Established external tools** (active plane, invoked as subprocesses, never
  reimplemented): subfinder, httpx (project), dnsx, naabu, nmap, nuclei. Each
  invocation is wrapped by a scope check + rate limit + audit entry.

---

## 5. Repository structure

```
recon_platform/
  db/                      # 001_core_schema.sql (exists) + alembic/
  scope_engine/            # EXISTS — the authorization gate
  asset_graph/             # observation ingest + current-state rollups
  recon/
    passive/               # CT logs, passive DNS, Shodan/Censys, archives
    active/                # gated wrappers around established tools
  monitoring/              # diff loop + change scheduler
  intel/                   # signal scoring, correlation, triage
  testing/                 # automated active-test & exploitation orchestration (RoE-driven)
  risk/                    # risk scoring of findings
  reporting/               # report + remediation generation
  api/                     # FastAPI app, routers, auth, RLS session wiring
  portal/                  # frontend (or served templates)
  workers/                 # arq worker + task definitions
  audit/                   # audit-log writer + offsite shipping
  common/                  # config, db pool, logging, errors
  tests/                   # mirrors the tree
  docker-compose.yml
  CLAUDE.md                # this file
```

---

## 6. Modules — itemized spec & build order

Build in this order. Each phase ends with: tests written and passing, a short
note on what was built, and a stop for review. Acceptance criteria are listed.

### Phase 1 — Asset-graph write path  (`asset_graph/`)
**Purpose:** turn raw source output into the living, append-only asset model.
- `upsert_observation(observation)`: append an immutable row to
  `asset_observations`; find-or-create the `assets` row by
  `(organization_id, kind, canonical_key)`; roll up `last_seen`, merge
  `confidence` across sources, refresh the JSONB attribute bag, set `is_live`.
- `upsert_edge(...)`: same pattern for `asset_edges`.
- Canonicalization helpers per asset kind (normalize hostnames, ip:port, cert
  fingerprints) to produce stable `canonical_key`s.
- Confidence merge: combine multiple sources' confidence sensibly (don't just
  overwrite); document the rule.
**Acceptance:** ingesting the same asset from two sources creates ONE asset row,
two observation rows, and a merged confidence; tests cover dedup, rollup,
and edge creation.

### Phase 2 — Passive recon engine  (`recon/passive/`)
**Purpose:** continuous breadth with zero target contact. Each collector pulls
from a public source and emits observations into the Phase-1 write path.
- Collectors (start with CT logs — highest signal, cleanest): Certificate
  Transparency (crt.sh / certstream), passive DNS, Shodan + Censys (API keys),
  web archives (Wayback). Pluggable collector interface.
- Per-source dedup, confidence weighting, and provenance on every observation.
- **No collector may make a request to a discovered target** — public datasets
  only. (Resolving/fetching the target is active-plane work.)
**Acceptance:** a CT-log collector run against a real domain populates subdomains
as assets with provenance; collectors are unit-tested against fixture payloads.

### Phase 3 — Diff / monitoring loop  (`monitoring/`)
**Purpose:** "first to know." Detect what's new / changed / gone over time.
- Scheduler (arq cron) re-runs passive collectors per engagement on an interval.
- Diff engine compares observation history to surface NEW / CHANGED / REMOVED
  assets and edges since a prior point; emit change events.
- Semantic-aware where relevant (e.g. don't flag dynamic/randomized response
  noise as a real change).
**Acceptance:** introducing a new subdomain between two runs produces exactly one
NEW change event; removed assets flip `is_live` and produce a REMOVED event.
> **Table already exists (minimal, Phase 9):** `change_events` was created by
> `db/002_portal_support.sql` to back the portal's Changes feed. EXTEND it — add
> columns only, all nullable/defaulted; never rename/drop existing columns, and
> keep populating the ones the portal reads (`change_type,title,asset,source,signal,at`).

### Phase 4 — Intel: signal scoring, correlation, triage  (`intel/`)
- **Signal scoring:** score assets/changes by interestingness (freshly-appeared
  surface, exposed admin/login, new tech, expiring/odd certs, etc.).
- **Correlation:** group related signals (same host, same cert, same tech) and
  join external feeds (e.g. CVE feeds) against inventory technologies.
- **Triage queue:** an operator-facing ranked queue — what to look at first.
**Acceptance:** a high-signal change (new login endpoint on fresh subdomain)
ranks above low-signal noise; correlation links assets sharing a certificate.
> **Table already exists (minimal, Phase 9):** `triage_signals` was created by
> `db/002_portal_support.sql` to back the portal's Triage queue. EXTEND it — add
> columns only, all nullable/defaulted; keep populating
> (`signal,severity_class,headline,rationale,asset,status`) that the portal reads.
> ✅ DONE in `db/004_intel.sql` (additive: `signal_kind,confidence,evidence,
> asset_id,dedupe_key` + a partial unique index for idempotent upsert). Portal
> columns untouched and still populated.

### Phase 5 — Active recon  (`recon/active/`)  ✅ ⚠ gated
**Purpose:** confirm and enrich, with target contact — ONLY through the gate.
- Wrap established tools (dnsx, httpx, naabu, nmap service detection) as
  subprocess runners.
- **Every invocation:** call `authorize_active_test(scope, target, ...)` first;
  on DENY, do not run and write a deny to the audit log. On ALLOW, enforce the
  scope's rate limit and window, run, capture output as observations, write an
  allow + result summary to audit.
- Egress assumption: runs only from the active-plane deployment (see §8).
**Acceptance:** an out-of-scope or out-of-window target is never contacted and
produces an audited DENY; an in-scope target is enriched and audited ALLOW.
> ✅ DONE — `recon/active/` (`GatedActiveRunner` + `Executor` seam + `RateLimiter` +
> `DnsxTool`) and `audit/` (append-only sink). Gate hardened adversarially first
> (caught + fixed a `#`-fragment suffix bypass; include-strict/exclude-loose).
> Mockable executor (no binaries on the dev box). 161 tests green. Real tool
> execution is an active-plane deploy concern; everything verifiable without target
> contact is verified.

### Phase 6 — Automated active-testing & exploitation orchestration  (`testing/`)  ⚠ RoE-gated
**Purpose:** autonomously run testing and exploitation across the authorized
in-scope surface, governed by the engagement's Rules of Engagement. The platform
schedules, gates, runs, validates, and captures evidence — continuously, without
per-action human approval.
- The orchestrator iterates over in-scope assets and drives automated test/exploit
  modules (nuclei incl. exploit templates, Metasploit, sqlmap, etc.) per the RoE.
  Before each action it re-checks scope + window + RoE (test type, aggressiveness)
  and applies rate limits; on a miss it does not act and writes a DENY to audit;
  on a pass it runs, captures evidence, and writes an ALLOW + result to audit.
- **Automated proof-of-exploitability:** for each candidate vuln, safely confirm
  exploitability within the RoE (non-destructive by default), attach evidence.
- **Aggressiveness & destructive actions** follow the RoE dial: intrusive and
  destructive/DoS modules execute only when the engagement RoE opts in.
- **Hard limits (enforce in code):** authorized-scope only (no action without an
  authorization record); no worm/self-spreading behavior; lateral movement and
  persistence only where RoE authorizes, and must be removable + logged. Reaffirm
  §1.C here.
**Acceptance:** an out-of-scope or RoE-disallowed action (e.g. a destructive test
when the RoE hasn't opted in) is refused and audited; automated exploitation of an
in-scope, RoE-permitted target produces validated findings with evidence and a
full audit trail.
> ✅ DONE — `testing/` (`RulesOfEngagement` dial + `authorize_test_action` gate +
> `ExploitOrchestrator` + `NucleiModule`) on the Phase-5 chassis. §1.C enforced in
> code: no scope/RoE ⇒ deny all; DESTRUCTIVE/EXPLOITATION/PERSISTENCE/LATERAL are
> explicit opt-ins; persistence/lateral must declare `requires_cleanup` (raises
> otherwise); NO self-propagation capability exists; evidence redacted of secrets;
> only CONFIRMED candidates become findings. `db/005` extends findings additively.
> 185 tests green; live demo wrote a validated Critical finding with a full audit
> trail + redacted evidence. Real tool execution is an active-plane deploy concern.

### Phase 7 — Risk scoring  (`risk/`)  ✅
- Score confirmed findings (severity × exposure × asset importance); dedup
  duplicate findings; track finding lifecycle (open/triaged/reported/resolved).
**Acceptance:** equivalent findings dedup; scores are reproducible and explained.
> **Table already exists (minimal, Phase 9):** `findings` was created by
> `db/002_portal_support.sql` to back the portal's Findings view. EXTEND it — add
> scoring/dedup columns only, all nullable/defaulted; keep the existing
> `code,severity,title,asset,status,found_at` and lifecycle status values intact.
> ✅ DONE in `db/006_risk.sql` (additive: `risk_score,risk_band,risk_rationale,
> risk_key,occurrences` + a risk-ranked index). `risk/` = deterministic
> `score_finding` (severity × exposure × asset-importance, explained), canonical
> `risk_key="<issue>@<host>"` dedup, lifecycle transition validator, idempotent
> persist. Portal columns untouched. 206 tests green; live demo ranked the Acme
> findings (Phase-6 exploit finding → crit 98) and persisted risk_* for the portal.

### Phase 8 — Reporting & remediation  (`reporting/`)  ✅
- Generate client/program-ready reports (Markdown → optionally PDF) from
  findings, with evidence and audit references.
- Remediation guidance per finding type.
- **One quote per external source max; never paste large copyrighted blocks.**
**Acceptance:** a report renders from seeded findings with evidence + reproducible
steps the operator wrote (not auto-generated exploits).
> **Table already exists (minimal, Phase 9):** `reports` was created by
> `db/002_portal_support.sql` to back the portal's Reports list. EXTEND it — add
> body/evidence/URI columns only, all nullable/defaulted; keep
> `code,title,format,finding_count,document_uri,generated_at` that the portal reads.
> ✅ DONE in `db/007_reports.sql` (additive: reports `body,summary,severity_counts,
> dedupe_key` + findings `reproduction`). `reporting/` = per-type remediation KB
> (original, one ref each), deterministic Markdown renderer (auth header → exec
> summary → ranked findings w/ redacted evidence + OPERATOR-authored reproduction,
> never auto-generated + remediation + audit refs), generator + idempotent store +
> optional lazy PDF. 222 tests green; live demo produced acme_report.md for the
> Acme engagement. Portal columns untouched.

### Phase 9 — API + multi-tenant portal  (`api/`, `portal/`)  ✅
- FastAPI routers: engagements, scopes (POST a client-letter form or bounty
  policy → adapter → `ScopeRecord` → persisted), assets, changes, triage queue,
  findings, reports, audit.
- Authn (sessions/JWT), RBAC, and the RLS session wiring from §7.
- Portal: operator console + a read-only client view (clients see only their
  engagement's results). Frontend can deploy to Cloudflare Pages; API stays on
  the VM.
**Acceptance:** a client user can read only their own engagement's data
(RLS-enforced); posting a scope persists canonical targets that enforce correctly.
> ✅ DONE (two passes). Part A: app shell + auth bar + Overview. Remainder: five
> RLS-scoped routers (`assets` + observation drawer, `findings` risk-ranked,
> `reports` list + Markdown body, `audit` operator-only) and **`POST
> /api/engagements/{id}/scope`** (client-letter/bounty form → adapter →
> `scope_persist` writes scope_records+targets+authorization_sources, replaces the
> prior active scope, audited as `scope.update`). Six portal stub views replaced
> (incl. the Set-scope drawer). `db/008` (additive `CREATE OR REPLACE`) fixes a real
> divergence: the SQL `target_matches` didn't strip a `*.` `domain_suffix` prefix the
> app gate does, so `is_in_scope()` would wrongly DENY `api.acme.com` for a
> `*.acme.com` target — both §1 layers now agree (exclusions still win, junk fails
> closed). 233 tests green (+11: view isolation, audit operator-only, scope POST
> persists + ENFORCES via the chokepoint for letter AND bounty, replace/audit/422/
> cross-tenant-404). Live demo (`scripts/phase9_demo.py`) on recon: views serve live
> data, scope POST ⇒ is_in_scope allow/deny correct. Portal `tsc`+`vite build` clean.

### Phase 10 — Audit offsite + hardening  (`audit/`, ops)  ✅
- Audit writer used everywhere; nightly `pg_dump` + audit shipping to Cloudflare
  R2 / Backblaze (object-lock if available).
- Rate-limit middleware, secret handling review, dependency pinning.
**Acceptance:** audit rows are append-only end-to-end; a restore from the offsite
dump works.
> ✅ DONE. `audit/objectstore.py` (S3-compatible R2/B2, hand-rolled **SigV4** — no
> boto3, KAT-verified vs AWS vectors — + **Object Lock COMPLIANCE** WORM headers,
> write-only client), `backup.py` (`pg_dump` full DB **+ dedicated audit_log export**,
> sha256 + `manifest.json`, ship under lock; failed run **ALARMS** + raises, never
> silent), `restore.py` (verify sha256 vs manifest → `pg_restore`; mismatch fails
> loud), `schedule.py` (nightly arq cron + `run_scheduled_backup`) + `scripts/
> backup_now.py` (non-zero exit on failure). `api/ratelimit.py` (token-bucket
> middleware, per principal/IP, 429+Retry-After, inside CORS). Secrets: all via
> pydantic-settings env, `.env.example` + `.gitignore` added, none logged/baked
> (tests). `ops/PRODUCTION.md` = secret + prod-config review (RECON_ENVIRONMENT gate,
> recon_app least-priv, CORS, write-only ship credential, restore runbook); deps
> pinned. **Restore PROVEN** offline (in-process S3 mock) + via docker `pg_dump`/
> `pg_restore` roundtrip test + live on recon (`scripts/backup_demo.py`: artifacts
> LOCKED, WORM delete⇒403, checksums verified, DB reconstructed incl. audit_log).
> 248 tests green; portal tsc/vite/vitest clean.

---

## 7. Multi-tenancy & Row-Level Security (required)

- Every tenant-scoped table carries an `organization_id` (and/or
  `engagement_id`). Enable Postgres RLS with policies keyed off a per-request
  setting (e.g. `SET LOCAL app.current_org = $1`) established at the start of
  each authenticated DB session.
- The API sets the tenant context from the authenticated principal; clients can
  only ever read rows for their own engagement. Add tests that prove a tenant
  cannot read another tenant's assets/findings even with a crafted request.
- Do NOT rely on application filtering alone — RLS is the backstop.

---

## 8. Deployment

- **Passive plane + portal + DB + Redis:** one Oracle Cloud *Always Free* Ampere
  VM (ARM). Postgres + Redis + FastAPI + passive workers + scheduler via
  docker-compose. Pick the home region deliberately (data residency / NDPR —
  operator is in Nigeria). Provide the compose file and a provisioning script.
- **Portal frontend + backups:** Cloudflare Pages (static frontend) and R2
  (nightly DB dumps + audit offsite; free egress).
- **Active plane:** a SEPARATE, *paid*, per-engagement box (e.g. Hetzner ~€4/mo)
  with a static, client/program-registered egress IP. Stand up for the window,
  tear down after. Egress firewall allowlisted to the engagement's scope as a
  network backstop. Provide infra-as-code/scripts but DO NOT run active workers
  from the free passive plane.
- **Secrets:** env/secret store only. Never commit keys. Document required env
  vars in `.env.example`.
- **Cloud AUP:** active testing must comply with the active-plane provider's
  acceptable-use policy; document this requirement in the active-plane README.

---

## 9. Engineering standards

- Type-hinted, `ruff`/`black`/`mypy` clean. Small, composable functions.
- Tests-first on the gate/ingest paths. Every safety property in §1 has at least
  one test asserting it.
- Structured logging; never log secrets, tokens, or raw credentials.
- Idempotent ingest (re-running a collector must not duplicate assets).
- Clear errors that fail closed.
- Conventional commits; one phase per branch; PR-sized changes.

## 10. How to work

1. Confirm you've read §1 and §2. Restate §1's authorization binding and the §1.C
   hard limits in your own words before starting.
2. Build phase by phase. Default to automation and full capability within scope;
   write tests, run them, show results, then pause.
3. If a task would remove the authorization binding, operate without an
   authorization record, or add worm/self-spreading behavior, STOP and raise it
   instead of working around it.
4. Keep `CLAUDE.md` and a `PROGRESS.md` updated as phases complete.
```
```
