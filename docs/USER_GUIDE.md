# Sentinel — Recon Platform: Portal User Guide

A navigation-and-usage guide to the portal **as it is built today**. It describes
the real screens, controls, and drawers you will see, the differences between the
two user roles, and the core workflows end to end.

> This guide documents only what exists in the running portal. Where a control is
> present but not yet wired, or a capability is server-side only, it is called out
> in **[Current limitations](#10-current-limitations)** rather than described as
> working. Screen labels below are the exact text the UI shows.

---

## Table of contents

1. [What this platform is](#1-what-this-platform-is)
2. [The two roles: Operator and Client](#2-the-two-roles-operator-and-client)
3. [The authorization context bar (the signature concept)](#3-the-authorization-context-bar-the-signature-concept)
4. [The persistent chrome: rail and topbar](#4-the-persistent-chrome-rail-and-topbar)
5. [Navigation map](#5-navigation-map)
6. [Screen-by-screen reference](#6-screen-by-screen-reference)
   - [6.1 Overview](#61-overview)
   - [6.2 Engagements (+ Set-scope drawer)](#62-engagements--set-scope-drawer)
   - [6.3 Asset surface (+ Observation-history drawer)](#63-asset-surface--observation-history-drawer)
   - [6.4 Changes](#64-changes)
   - [6.5 Triage queue](#65-triage-queue)
   - [6.6 Findings (+ Evidence / Reproduction drawer)](#66-findings--evidence--reproduction-drawer)
   - [6.7 Reports (+ Body / Markdown download)](#67-reports--body--markdown-download)
   - [6.8 Audit log](#68-audit-log)
7. [Core workflows, step by step](#7-core-workflows-step-by-step)
8. [Reading the safety & integrity surface](#8-reading-the-safety--integrity-surface)
9. [Empty states & FAQ — "why am I seeing no data?"](#9-empty-states--faq--why-am-i-seeing-no-data)
10. [Current limitations](#10-current-limitations)

---

## 1. What this platform is

Sentinel is a **continuous, authorization-gated cybersecurity assessment
platform**. It keeps a living map of the attack surface you are *authorized* to
assess for a client or bug-bounty program, watches that surface for changes, and
helps you triage, confirm, risk-rank, and report security findings.

The portal you are reading about is the **passive plane + operator/client
console**: it reads and displays this data and lets an operator configure an
engagement's authorized scope. **The portal itself never contacts a target** —
active testing happens on a separate, gated "active plane" that is not part of
this console.

---

## 2. The two roles: Operator and Client

The portal has two roles. What you see is decided by your role, and — for
clients — by which engagement you belong to. The role boundary is enforced on
the server (row-level security + role checks), so it is a real security boundary,
not just a UI preference.

| | **Operator** | **Client** |
|---|---|---|
| Who | The security professional running engagements | A read-only stakeholder for one engagement |
| Overview | Full, incl. **Top triage** panel | Full, **without** Top triage |
| Engagements | ✅ view + **Set scope** | ❌ hidden |
| Asset surface | ✅ | ✅ (own org only) |
| Changes | ✅ | ✅ (own engagement only) |
| Triage queue | ✅ | ❌ hidden |
| Findings | ✅ | ✅ (own engagement only) |
| Reports | ✅ | ✅ (own engagement only) |
| Audit log | ✅ | ❌ hidden |

A client only ever sees **their own** organization's and engagement's data. Even
if a client tried to reach an operator-only page directly, the server refuses it.

> **Previewing the client view.** An operator can switch the console to "Client
> view" using the topbar toggle (see [§4](#4-the-persistent-chrome-rail-and-topbar))
> to preview what a client sees. A client account can never switch *up* to
> operator — that button is disabled for them, and the server would reject it
> regardless.

---

## 3. The authorization context bar (the signature concept)

Across the top of every screen, just under the toolbar, sits the **authorization
context bar**. It is always present, and it answers one question at a glance:
*"What am I authorized to act on right now?"*

It has two states:

**Authorized (emerald, shield icon).** An engagement is in context. The bar shows:
- **Authorized engagement** — the engagement name and its status (e.g. *Active*).
- **Scope** — e.g. `2 in · 1 excluded` (how many include and exclude rules define
  the authorized surface).
- **Window** — the engagement's active time window (e.g. `20 Jun → 03 Jul 2026`,
  or `Open-ended`).
- **Rules of engagement** — a row of pips and a level label `L0`–`L4` (the
  "potency dial" — how aggressive testing is allowed to be).
- **Switch** (operator only) — a control on the right that takes you to the
  Engagements page.

**Locked (neutral, lock icon).** When **no engagement is selected** (or its
context can't be loaded), the bar reads **"No engagement selected / Active
capability locked."** This is the platform's core safety principle made visible:
without a confirmed authorized engagement, the system treats active capability as
off. You will still see passive data you have access to, but the bar is telling
you there is no authorization context bound.

> Why it's always there: active capability in this platform is *bound to an
> authorization record*. The bar is the constant, honest reminder of whether that
> binding is present — it is the product's identity.

_[Screenshot placeholder: authorized (emerald) bar vs locked (lock) bar.]_

---

## 4. The persistent chrome: rail and topbar

**Left rail**
- **Brand** — "Sentinel · Recon Platform".
- **Navigation** (under the "Operations" label) — the destinations in
  [§5](#5-navigation-map). Operator-only items are hidden in the client view.
- **Plane indicators** (bottom):
  - **Passive plane — live**: the always-on passive/data plane (this console).
  - **Active plane — engaged / idle**: shows *engaged* when an engagement is in
    context, *idle* otherwise. This reflects whether an authorization context is
    selected; it is an indicator, not a live feed of target testing.

**Topbar**
- **Menu button** (☰) — toggles the rail on small screens.
- **Search box** ("Search assets, findings, hosts…", with a ⌘K hint) — see
  [Current limitations](#10-current-limitations); it is a placeholder and not yet
  wired.
- **View as** — a two-button toggle: **Operator** / **Client view**. Operators
  use this to preview the client experience. (Disabled for client accounts.)
- **New engagement** (operator only) — navigates to the Engagements page. (It
  does not open a create form — see [Current limitations](#10-current-limitations).)
- **Account avatar** — decorative; no menu is wired yet.

---

## 5. Navigation map

```mermaid
flowchart TD
    Shell["App shell<br/>(rail + topbar + authorization bar — always visible)"]

    Shell --> OV["Overview /"]
    Shell --> EN["Engagements /engagements 🔒op"]
    Shell --> AS["Asset surface /assets"]
    Shell --> CH["Changes /changes"]
    Shell --> TR["Triage queue /triage 🔒op"]
    Shell --> FN["Findings /findings"]
    Shell --> RP["Reports /reports"]
    Shell --> AU["Audit log /audit 🔒op"]

    OV -. "Open feed" .-> CH
    OV -. "Triage queue" .-> TR
    EN --> ENd["Set-scope drawer"]
    AS --> ASd["Observation-history drawer"]
    FN --> FNd["Finding detail drawer<br/>(evidence + reproduction)"]
    RP --> RPd["Report drawer<br/>(Markdown body + download)"]

    classDef op fill:#1f2a37,stroke:#3ecf8e,color:#dfe7ef;
    class EN,TR,AU op;
```

`🔒op` = operator-only (hidden from clients and blocked by the server). Dotted
arrows are shortcut links on the Overview page. Boxes ending in "drawer" are
side panels that slide in over the current screen.

Plain-text version of the same map:

```
App shell (rail + topbar + authorization bar)
├─ Overview            /            ──"Open feed"──▶ Changes
│                                   ──"Triage queue"──▶ Triage queue
├─ Engagements         /engagements   🔒 operator   └─ Set-scope drawer
├─ Asset surface       /assets                      └─ Observation-history drawer
├─ Changes             /changes
├─ Triage queue        /triage         🔒 operator
├─ Findings            /findings                    └─ Finding detail drawer
├─ Reports             /reports                     └─ Report drawer (download)
└─ Audit log           /audit          🔒 operator
```

---

## 6. Screen-by-screen reference

Every screen follows the same shape: a page title with a one-line description, then
one or more **panels**. Each panel loads independently and shows its own
**loading**, **error** ("Couldn't load this" with a **Retry** button), or **empty**
state, so one slow query never blanks the whole page.

### 6.1 Overview

**Path:** `/` · **Purpose:** the live situational picture for your authorized
engagement.

- **Four KPI tiles:** **Assets tracked**, **New surface (7d)**, **Open findings**
  (may show a "N crit" note), **Active engagements**.
- **Attack surface over time** — an area chart of total vs **New** assets across
  recent weekly buckets ("authorized scope"). Hover for a tooltip.
- **Findings by severity** — a donut + legend of open findings by severity
  (Critical / High / Medium / Low / Info).
- **Recent changes** — the latest few change events; **Open feed** jumps to
  [Changes](#64-changes).
- **Top triage** *(operator only)* — the top few triage signals; **Triage queue**
  jumps to [Triage queue](#65-triage-queue). Clients do not see this panel.

**What you do here:** get oriented at the start of a session; jump to the feed or
the triage queue.

### 6.2 Engagements (+ Set-scope drawer)

**Path:** `/engagements` · **Operator only.** · **Purpose:** the operator console
where each engagement binds active capability to an authorized scope and a Rules-
of-Engagement level.

**The table** lists engagements with columns: **Engagement** (name + status),
**Kind** (e.g. *Client pentest*, *Bounty program*), **Window**, **RoE** (a pip
track for level 0–4), **Scope** (`N in · M ex`), **Findings** (count), and a
**Set scope** button per row.

**Set-scope drawer** (opens from **Set scope**). Titled **"Set authorized scope."**
This is how you load a client letter or bounty policy into the platform. Saving it
**replaces the engagement's current active scope and takes effect immediately at
the gate.** Fields:

- **Source** — choose **Client letter** or **Bounty policy** (chips).
- **In scope (one per line)** — the targets you are authorized to assess, one per
  line (e.g. `*.acme.com`, `203.0.113.0/24`).
- **Out of scope (exclusions win)** — targets to exclude. Exclusions always
  override includes.
- **Allowed test types** — toggle chips: `recon_active`, `web_owasp`,
  `auth_probe`, `network_scan`, `exploitation`.
- **Rate limit (req/min)** — a politeness/safety cap (digits only).
- **RoE level — the potency dial** — a 0–4 slider plus a free-text note (e.g.
  "Aggressive · automated exploitation on · destructive off").
- **Save scope** / **Cancel.** Validation errors (e.g. no in-scope target) appear
  inline in red; a server rejection shows its reason.

**What you do here:** set up or update an engagement's authorized boundary. See
the [workflow in §7.1](#71-set-up-an-engagement-and-its-scope).

### 6.3 Asset surface (+ Observation-history drawer)

**Path:** `/assets` · **Both roles.** · **Purpose:** the living, append-only model
of authorized attack surface; every value carries source provenance.

- Header shows **Assets · N tracked** and a filter: **All** / **Live only**.
- **Table** columns: **Asset** (canonical key + optional label), **Kind** (e.g.
  subdomain, service), **Sources** (which collectors saw it), **Confidence** (a
  0–1 bar), **State** (`live` / `not-live`), **Last seen**.
- **Click any row** to open the **Observation-history drawer**: a detail list
  (Confidence, State, First seen, Last seen, Sources), an **Attributes** section
  if present, and **Observation history** — a timeline of each observation (source
  + when + any attributes). If there are none, it reads "No observations recorded."

**What you do here:** browse the discovered surface; open an asset to see exactly
when and from which source each fact about it came.

### 6.4 Changes

**Path:** `/changes` · **Both roles.** · **Purpose:** "speed-to-know" — what
entered, shifted, or left your authorized surface, derived from observation
history.

- Header: **Change feed** with a filter: **All** / **New** / **Changed** /
  **Removed**.
- Each item shows a colored tag (**NEW** / **CHG** / **REM**), a title and the
  **asset**, then the source, a relative time, and a **signal** score.

**What you do here:** scan for newly appeared or recently changed surface — the
most likely place to find something worth investigating first.

### 6.5 Triage queue

**Path:** `/triage` · **Operator only.** · **Purpose:** a ranked, explainable
queue of **hypotheses** (leads) to investigate first.

> **Important — these are not findings.** The page header says so explicitly: the
> rows are *interestingness signals / leads*, not confirmed vulnerabilities. A
> lead becomes a finding only after it is validated (which happens off this
> screen). CVE-derived rows are labelled as hypotheses with a confidence
> percentage.

- Header: **Signals · ranked by interestingness** with a severity filter (**All** /
  **Critical** / **High** / **Medium** / **Low**).
- Each row: a **score** pill (color = severity class), the **headline**, a **kind
  badge** (e.g. `FRESH SURFACE`, `SENSITIVE HOST`, `EXPOSED LOGIN`, `TECH`, `CERT`,
  `REAPPEARED`, `CVE HYPOTHESIS`), a one-line **rationale**, the **asset**, and —
  for hypotheses — `hypothesis · N% confidence`.
- The loading state reads **"Scoring signals…".**

**What you do here:** decide what to look at first; the highest-signal leads sort
to the top.

### 6.6 Findings (+ Evidence / Reproduction drawer)

**Path:** `/findings` · **Both roles.** · **Purpose:** confirmed, evidence-backed,
risk-ranked issues. Unlike triage, these are **validated**, not hypotheses.

- Header: **Findings · ranked by risk** with a filter: **All** / **Open**.
- **Table** columns: **Risk** (a colored score pill), **Severity**, **Finding**
  (code + title, with `×N` if the issue recurs), **Asset**, **Status** (Open /
  Triaged / Validated / Reported / Resolved), **Seen**.
- **Click a row** to open the **finding detail drawer**:
  - A detail list: Severity, Risk score (and band), Status, Validated (yes/no),
    Module (which tool validated it, or "manual"), Occurrences, First seen.
  - **Why this score** — the plain-language risk rationale, when present.
  - **Evidence (secrets redacted)** — the captured evidence as JSON. Secrets are
    stripped before storage, so it is safe to read. If none, it reads "No
    structured evidence attached."
  - **Reproduction** — either "Operator-authored steps are included in the
    generated report," or, if none yet, "No operator reproduction recorded yet —
    documented in the report, never auto-generated." (Reproduction steps are the
    operator's words; the platform never fabricates exploit steps.)

**What you do here:** read a confirmed issue, its evidence, and its risk; decide
whether it goes into a report. See [§7.4](#74-read-a-finding-and-its-evidence).

### 6.7 Reports (+ Body / Markdown download)

**Path:** `/reports` · **Both roles.** · **Purpose:** the client/program-ready
deliverables generated from findings and evidence.

- Header: **Generated reports.** Table columns: **Report** (code + title),
  **Findings** (count), **Format**, **Generated**.
- **Click a row** to open the **report drawer**: a **Download Markdown** button
  and a preview of the rendered report body. If a row has metadata but no stored
  body, the drawer shows "No body stored."

**What you do here:** open the latest report, read it, and download the Markdown
to hand to the client. See [§7.5](#75-generate-and-download-a-client-report).

### 6.8 Audit log

**Path:** `/audit` · **Operator only.** · **Purpose:** the append-only,
**immutable** record of every consequential decision — every scope allow *and*
deny, every test launch, every scope change, every report action. This is the
evidence that each action was authorized.

- Header: **Decisions · immutable** with a filter: **All** / **Allows** /
  **Denies**.
- **Table** columns: **When**, **Decision** (a green **allow** or red **deny**
  tag), **Action** (+ a reason line), **Target**, **Actor**.

**What you do here:** prove (to yourself, a client, or a court) that everything the
platform did was inside authorized scope. See
[§8.1](#81-how-to-read-the-audit-log-and-why-it-matters).

---

## 7. Core workflows, step by step

### 7.1 Set up an engagement and its scope

*Role: Operator.* You load a signed client letter or a bounty policy so the
platform knows exactly what you're authorized to assess.

1. In the rail, click **Engagements**.
2. Find the engagement row and click **Set scope** on the right. The **Set
   authorized scope** drawer slides in.
3. Choose the **Source**: **Client letter** (you transcribe the signed letter) or
   **Bounty policy** (you paste the program's scope).
4. In **In scope (one per line)**, enter each authorized target on its own line —
   e.g. `*.acme.com` then `203.0.113.0/24`.
5. In **Out of scope (exclusions win)**, list anything to exclude — e.g.
   `payments.acme.com`.
6. Toggle the **Allowed test types** you're permitted to run.
7. Set a **Rate limit (req/min)** if the authorization specifies one.
8. Set the **RoE level** slider (0 = passive only … 4 = maximum aggression) and
   add a short RoE note.
9. Click **Save scope.** On success the drawer closes and the table refreshes; the
   authorization bar now reflects the new scope counts and RoE.
   - If you left In-scope empty (or the form is invalid), you'll see a red error
     and nothing is saved.

> What just happened: the platform converted your form into a canonical scope
> record and made it the engagement's active authorization. From that moment, the
> gate allows in-scope targets and denies everything else — and your change is
> recorded in the [Audit log](#68-audit-log) as a `scope.update`.

### 7.2 Review the discovered surface and what changed

*Role: Operator or Client.*

1. Click **Asset surface**. Use **Live only** to hide assets that are no longer
   responding.
2. Click any asset row to open its **Observation history** and see when each fact
   was last seen and by which source.
3. Click **Changes** (or **Open feed** from the Overview). Filter by **New**,
   **Changed**, or **Removed** to focus on, say, brand-new surface.

### 7.3 Work the triage queue

*Role: Operator.*

1. Click **Triage queue.**
2. Read the top rows first — they're ranked by signal. Use the severity filter to
   focus (e.g. **Critical**).
3. Read each row's **rationale** and **kind badge** to understand *why* it surfaced.
   Remember: these are **hypotheses** to investigate, not confirmed issues.
4. Investigate/validate a lead off-platform; confirmed issues show up later under
   [Findings](#66-findings--evidence--reproduction-drawer).

### 7.4 Read a finding and its evidence

*Role: Operator or Client.*

1. Click **Findings.** The list is ranked by risk; use **Open** to hide resolved
   items.
2. Click a finding row to open its drawer.
3. Read **Why this score** for the risk rationale, then **Evidence (secrets
   redacted)** for the captured proof.
4. Check **Reproduction** — if steps exist, they're carried into the generated
   report.

### 7.5 Generate and download a client report

*Role: Operator or Client (read/download).* Reports are produced by the platform
from validated findings; the portal lets you read and download them.

1. Click **Reports.**
2. Click the report row you want. The drawer opens with the rendered body.
3. Click **Download Markdown** to save the `.md` file to hand to the client.
   - If the row shows "No body stored," the report has metadata only and needs to
     be regenerated to capture its body.

> Note on PDF: the portal's download is **Markdown**. PDF rendering exists only
> server-side and only where the PDF library is installed; it is not a button in
> the portal.

---

## 8. Reading the safety & integrity surface

This is the part of the product that makes it defensible, not just useful.

### 8.1 How to read the Audit log, and why it matters

Open **Audit log** (operator). Each row is one decision the platform made:

- **Decision** — a green **allow** or a red **deny**. *Denies are not failures* —
  they are proof the gate refused an out-of-scope or out-of-window action. A
  healthy log has both.
- **Action** — what was attempted (e.g. a scope check, a test launch, a
  `scope.update`), with a short reason.
- **Target** — the host/URL/asset the decision was about.
- **Actor** — who or what triggered it (an operator, or a system worker).

Use the **Allows / Denies** filter to, for example, show only denies and confirm
that everything *outside* scope was correctly refused. The log is **append-only
and immutable** — entries can never be edited or deleted, which is exactly what
makes it usable as evidence that each action was authorized.

### 8.2 What the authorization bar's locked state means

If the bar shows **"Active capability locked,"** there is no authorized engagement
in context. Treat it as: *the platform will not consider any active capability
authorized right now.* You can still browse passive data you have access to. To
get a context, an operator selects/loads an engagement (Engagements →
[Set scope](#62-engagements--set-scope-drawer)); a client's context is their
assigned engagement.

### 8.3 The Operator/Client boundary as you experience it

- As a **client**, operator-only destinations (Engagements, Triage queue, Audit
  log) simply aren't in your rail, and you only ever see your own engagement's
  data. Trying to reach them directly fails on the server.
- As an **operator**, you can flip to **Client view** to preview exactly what a
  client sees (their nav shrinks, Top triage disappears). Flip back with the same
  toggle. Previewing never grants a client any extra access — it only *removes*
  things from your own view.

---

## 9. Empty states & FAQ — "why am I seeing no data?"

Empty panels are normal and expected early in an engagement. Each view explains
itself; here's the quick reference.

| Where | Empty message | Why / what to do |
|---|---|---|
| Overview · surface chart | "No surface history yet" | No passive collection has run for this engagement yet. |
| Overview · severity donut | "No findings yet" | No confirmed findings exist yet. |
| Overview · recent changes | "No recent changes" | Nothing entered/left the surface in the window. |
| Overview · top triage | "Triage queue empty" | The intel engine hasn't scored anything yet (operator only). |
| Asset surface | "No assets tracked" | Run a passive collector to populate the surface. |
| Asset drawer · history | "No observations recorded." | The asset exists but has no recorded observation rows yet. |
| Changes | "No changes in view" | Nothing matches the current filter. Try **All**. |
| Triage queue | "Triage queue empty" | No signals scored yet. |
| Findings | "No findings" | No validated findings yet (they appear after exploitation validates a lead). |
| Findings drawer · evidence | "No structured evidence attached." | The finding has no machine-captured evidence. |
| Reports | "No reports yet" | No report has been generated for this engagement. |
| Report drawer | "No body stored" | The report row has metadata only; regenerate it to capture the body. |
| Audit log | "No audit entries" | No decisions recorded yet for this engagement (operator only). |

**FAQ**

- **A whole page says "Couldn't load this."** That's the error state for a failed
  request; it includes a hint and a **Retry** button. Common causes: your session
  isn't authenticated (401), your role isn't allowed (403 — e.g. a client hitting
  operator data), or the backend is unreachable.
- **The page is blank where a panel should be.** Each panel loads independently;
  if one is still loading you'll see a skeleton/"Loading…". Give it a moment or
  hit **Retry** if it errored.
- **I'm a client and don't see Engagements/Triage/Audit.** That's by design —
  those are operator-only.
- **Why does an asset show "not-live"?** It was seen before but a recent passive
  sweep no longer observes it. Use **Live only** to hide these.
- **Triage shows a CVE but Findings is empty.** Expected: triage shows
  *hypotheses*. A hypothesis only becomes a finding after validation.
- **The authorization bar is locked.** No engagement is in context — see
  [§8.2](#82-what-the-authorization-bars-locked-state-means).

---

## 10. Current limitations

Documented honestly so you don't look for things that aren't there yet. These are
known follow-ups, not bugs.

- **No in-app login/logout.** There is no sign-in screen or account menu. Your
  session is whoever the deployment's configured bearer token identifies (in the
  current deployment, the reverse proxy injects the right token per portal URL).
  Real session-cookie authentication is a planned follow-up. The account avatar in
  the topbar is decorative.
- **Search box and ⌘K are not wired.** The toolbar search field and its ⌘K hint
  are visual placeholders; typing in it does nothing yet.
- **"New engagement" doesn't create one.** The button only navigates to the
  Engagements list. Engagements are provisioned out-of-band (e.g. by the seed/admin
  process); the portal's write action is configuring **scope + RoE** on an existing
  engagement via the Set-scope drawer.
- **The authorization bar's "Switch" only navigates.** It takes an operator to the
  Engagements page; it is not yet a live engagement-picker that re-points the
  context. Your in-context engagement is the one your session is assigned.
- **Triage and Findings status are read-only in the UI.** You can read and filter
  them, but there are no dismiss/promote/change-status controls in the portal yet.
- **Reports download Markdown only.** PDF generation is server-side and only where
  the PDF library is installed; it is not a portal button.
- **The portal is read-mostly.** The single write action in the entire UI is the
  operator's **Save scope**. Everything else is viewing/filtering.

---

_Screens described here reflect the portal as built. Insert screenshots at the
marked placeholders (e.g. the authorization bar's two states, the Set-scope
drawer, a finding's evidence drawer) when capturing a live environment._
