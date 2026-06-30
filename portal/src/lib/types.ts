// API response types — the contract between portal and FastAPI backend.
// These mirror api/schemas.py. Keep the two in sync.

export type Role = "operator" | "client";

export interface Principal {
  display_name: string;
  role: Role;
  organization_id: string;
  // The engagement the session is currently scoped to (drives the auth bar).
  engagement_id: string | null;
}

// /api/session/me and /api/auth/login return the principal plus the session's
// CSRF token (sent back as X-CSRF-Token on state-changing requests).
export interface SessionInfo extends Principal {
  csrf_token?: string | null;
}

export type EngagementStatus =
  | "draft"
  | "active"
  | "paused"
  | "closed"
  | "revoked";

export interface ScopeTarget {
  disposition: "include" | "exclude";
  match_type: string;
  pattern: string;
}

export interface EngagementSummary {
  id: string;
  name: string;
  kind: string; // human label, e.g. "Client pentest"
  status: EngagementStatus;
  window: string; // pre-formatted, e.g. "01 Jul → 14 Jul 2026" or "Open-ended"
  roe_level: number; // 0..4 — the RoE potency dial
  roe_text: string;
  includes: number;
  excludes: number;
  assets: number;
  findings: number;
  targets: ScopeTarget[];
}

// --- Engage (operator dispatches a gated active-plane job) ------------------

export type JobKind = "recon" | "validate" | "exploit" | "full";
export type JobStatus =
  | "queued"
  | "claimed"
  | "running"
  | "paused_approval"
  | "approved"
  | "done"
  | "failed"
  | "canceled";

export interface EngageRequest {
  kind: JobKind;
  run_exploit: boolean;
  note?: string | null;
}

export interface Job {
  id: string;
  engagement_id: string;
  kind: JobKind;
  status: JobStatus;
  run_exploit: boolean;
  roe_level: number;
  requested_by: string;
  agent_id?: string | null;
  paused_reason?: string | null;
  stats: Record<string, unknown>;
  error?: string | null;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface Kpi {
  value: number;
  delta?: string | null;
  up?: boolean | null;
  note?: string | null;
}

export interface OverviewKpis {
  assets_tracked: Kpi;
  new_surface_7d: Kpi;
  open_findings: Kpi;
  active_engagements: Kpi;
}

export interface SurfacePoint {
  bucket: string; // e.g. "W-7", "Now"
  assets: number;
  new: number;
}

export type SeverityName = "Critical" | "High" | "Medium" | "Low" | "Info";

export interface SeveritySlice {
  severity: SeverityName;
  count: number;
}

export type ChangeType = "new" | "changed" | "removed";

export interface ChangeEvent {
  id: string;
  type: ChangeType;
  title: string;
  asset: string;
  source: string;
  at: string; // relative or ISO; rendered as-is
  signal: number;
}

export type ScoreClass = "crit" | "high" | "med" | "low";

export type TriageStatus =
  | "queued"
  | "investigating"
  | "dismissed"
  | "promoted";

export interface TriageSignal {
  id: string;
  signal: number;
  severity_class: ScoreClass;
  headline: string;
  rationale: string;
  asset: string;
  // Phase-4 additive fields.
  signal_kind?: string | null;
  confidence?: number | null;
  status?: TriageStatus;
  at?: string | null;
  evidence?: Record<string, unknown>;
}

// --- Assets -----------------------------------------------------------------

export interface Asset {
  id: string;
  kind: string;
  canonical_key: string;
  label?: string | null;
  confidence: number;
  is_live: boolean;
  first_seen: string;
  last_seen: string;
  sources: string[];
  attributes: Record<string, unknown>;
}

export interface Observation {
  source: string;
  observed_at: string;
  confidence: number;
  attributes: Record<string, unknown>;
}

// --- Findings ---------------------------------------------------------------

export type FindingStatus =
  | "open"
  | "triaged"
  | "validated"
  | "reported"
  | "resolved";

export interface Finding {
  id: string;
  code: string;
  severity: SeverityName;
  title: string;
  asset: string;
  status: FindingStatus;
  module?: string | null;
  validated: boolean;
  risk_score?: number | null;
  risk_band?: ScoreClass | null;
  risk_rationale?: string | null;
  occurrences: number;
  has_reproduction: boolean;
  found_at: string;
  evidence: Record<string, unknown>;
}

// --- Reports ----------------------------------------------------------------

export interface ReportSummary {
  id: string;
  code: string;
  title: string;
  format: string;
  finding_count: number;
  summary?: string | null;
  severity_counts: Record<string, number>;
  generated_at: string;
}

export interface ReportDetail extends ReportSummary {
  body?: string | null;
  document_uri?: string | null;
}

// --- Audit ------------------------------------------------------------------

export type AuditDecision = "allow" | "deny";

export interface AuditEntry {
  id: string;
  at: string;
  actor: string;
  action: string;
  target?: string | null;
  decision?: AuditDecision | null;
  reason?: string | null;
}

// --- Scope submission (operator posts a client-letter form / bounty policy) --

export type ScopeSourceKind = "client_letter" | "bounty_policy";

export interface ScopeSubmission {
  source_kind: ScopeSourceKind;
  form: Record<string, unknown>;
  roe_level?: number | null;
  roe_text?: string | null;
}
