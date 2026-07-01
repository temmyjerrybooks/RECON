# Active plane — `recon-active-01` (51.15.184.22)

The **active plane** is the ONLY place target-contacting work runs. It is bound to
an authorization record and fails closed (CLAUDE.md §1). This box is separate from
the passive plane / portal (the Oracle box) and from the protected crypto bot.

- **Attributable egress IP:** `51.15.184.22` (register this with the client /
  bug-bounty program as the source of testing traffic).
- **AUP:** active testing must comply with the hosting provider's Acceptable-Use
  Policy. Keep aggression inside the engagement RoE; destructive/DoS only with an
  explicit RoE opt-in (§1.C).

## What's installed
- Toolchain: `nmap`, and the ProjectDiscovery suite `subfinder dnsx httpx naabu
  nuclei` (in `/usr/local/bin`; nuclei templates armed while egress was open).
- Platform code: `/opt/recon-active` (venv at `.venv`).
- Local control DB: PostgreSQL 16, db `recon`, schema migrations 001–009.
- Roles: `recon_app` (RLS-subject, NOSUPERUSER/NOINHERIT) + login role
  `recon_active` (member, **NOBYPASSRLS**). The worker connects as `recon_active`,
  `SET ROLE recon_app`, and pins the tenant GUCs — RLS enforced, never bypassed.

## The two safety layers (both must pass before a packet leaves)
1. **Application gate** — `authorize_active_test(scope, target, test_type)` runs per
   target in `GatedActiveRunner`. Out-of-scope / out-of-window / wrong test-type /
   malformed ⇒ DENY, the target is never handed to a tool, and a DENY is audited.
2. **Network backstop** — `egress-allowlist.sh` sets `OUTPUT` default-DROP except
   loopback, established replies, DNS, and the `recon_scope` ipset. Idle = empty set
   = the box can reach NO external target. INPUT/FORWARD are untouched (SSH safe).

```
/opt/recon-active/egress-allowlist.sh status          # show rules + scope set
/opt/recon-active/egress-allowlist.sh add 203.0.113.0/24   # authorize egress to scope
/opt/recon-active/egress-allowlist.sh del 203.0.113.0/24   # revoke
/opt/recon-active/egress-allowlist.sh disable         # OUTPUT ACCEPT (teardown)
```
Rules are in-memory (not persisted across reboot) on purpose: a reboot self-heals
to a non-armed state, and there is no console lockout risk. Re-run `enable` on
bring-up. (For a long-lived box, persist via `netfilter-persistent` + an `ipset`
restore unit — only after confirming SSH INPUT stays open.)

## Running an engagement — ONE neutral, autonomous command
`arm-and-run.sh` is the workhorse. It is source-agnostic (your own assets, a client
letter, or a bounty program — same path) and runs the whole pipeline autonomously,
with NO per-action approval. It provisions the engagement, DERIVES the egress
allowlist from the scope (CIDRs added directly; domains resolved to IPs), then runs
the gated pipeline; the only authorization check is the invisible per-target
`authorize_active_test()` — within scope it runs at full power.

```
arm-and-run.sh <name> <includes-csv> [excludes-csv] [roe_level] [test_types] [run_exploit]

# your own infra (recon only):
arm-and-run.sh "My infra" "203.0.113.10,vpn.example.com" "" 2 "recon_active" 0
# a client engagement, full pipeline incl. nuclei exploitation, RoE level 3:
arm-and-run.sh "Acme Q3" "203.0.113.0/24,*.acme.com" "payments.acme.com" 3 "recon_active,web_owasp" 1
```
- `run_exploit=1` runs the nuclei exploitation stage (still RoE-gated: it only does
  what the RoE level authorizes; destructive/DoS need an explicit RoE opt-in).
- Exclusions always win; out-of-scope targets are denied by BOTH the gate (never
  handed to a tool) and the network backstop. Every decision is audited.
- The **only** thing the platform requires is that the scope reflects targets you are
  authorized to assess — that authorization binding is the one line that stays (it's
  what keeps the work legal and the operator defensible). Everything around it is
  automated.

Teardown: `egress-allowlist.sh disable` and stop the box. The asset graph + immutable
audit trail remain as the evidence record.

## Optional: durable Oracle job-bridge agent
The portal-driven workflow is separate from the manual `arm-and-run.sh` workflow:
Oracle owns `engagement_jobs`, and Tirehive polls that queue with
`scripts/active_agent.py`. Use the optional systemd unit when you want that bridge
to survive SSH disconnects, process crashes, or a VPS reboot.

This does **not** reduce power. It only makes the existing queued-job path more
durable and observable through `journalctl`. The agent still runs the same gated
pipeline: scope/RoE checks first, then target contact only for authorized targets.

Install/update on Tirehive:
```bash
cd /opt/recon-active
cp deploy/active/systemd/recon-active-agent.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now recon-active-agent.service
systemctl status recon-active-agent.service
journalctl -u recon-active-agent.service -f
```

Configuration:
- `/opt/recon-active/.active.env` must contain `RECON_DATABASE_URL`.
- `RECON_ORG_ID` and `RECON_ENGAGEMENT_ID` may be set in `.active.env`.
- If those two are absent, `deploy/active/active-agent-runner.sh` reads the current
  values from `/opt/recon-active/.cc_org` and `/opt/recon-active/.cc_eng`.

Disable without touching the manual runner:
```bash
systemctl disable --now recon-active-agent.service
```

## Gate proof (self-owned, no third-party contact)
`scripts/active_recon_live.py` is the proof: scope = this box's loopback only.
- `127.0.0.1` (authorized) → real nmap runs, open services become assets, audited.
- `192.0.2.1` (out-of-scope) → DENIED, never handed to nmap, audited.
Run: `set -a; . /opt/recon-active/.active.env; set +a; .venv/bin/python scripts/active_recon_live.py`
