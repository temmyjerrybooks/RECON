// Engagements — the operator console. Each engagement binds active capability to
// an authorized scope and an RoE level. Operator-only (RequireOperator + the
// server's require_operator + RLS).
//
// The "Set scope" drawer is the §9 acceptance path: the operator transcribes a
// signed client letter (or pastes a bounty policy) into a structured form, POSTs
// it, and the backend runs it through the scope adapter -> canonical ScopeRecord
// -> persisted scope that the gate (`is_in_scope`) enforces immediately.
import { useEffect, useState } from "react";
import { Crosshair, Plus, ShieldCheck, Swords } from "lucide-react";

import { apiPost, ApiError, useApi } from "@/lib/api";
import { Drawer, Empty, Resolved } from "@/components/primitives";
import type {
  EngagementSummary,
  Job,
  JobKind,
  JobStatus,
  ScopeSourceKind,
  ScopeSubmission,
} from "@/lib/types";

const LIVE_STATUSES: JobStatus[] = ["queued", "claimed", "running", "paused_approval", "approved"];

export function Engagements() {
  const q = useApi<EngagementSummary[]>("/api/engagements", []);
  const [scopeFor, setScopeFor] = useState<EngagementSummary | null>(null);
  const [engageFor, setEngageFor] = useState<EngagementSummary | null>(null);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Engagements</h1>
          <p>
            Each engagement binds active capability to an authorized scope and a
            Rules-of-Engagement level.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <Crosshair size={15} color="#5b9df0" />
          <h3>Engagements</h3>
        </div>
        <Resolved q={q} loadingLabel="Loading engagements…">
          {(data) =>
            data.length === 0 ? (
              <Empty icon={Crosshair} h="No engagements" p="Create an engagement to bind authorized scope and an RoE level." />
            ) : (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Engagement</th>
                    <th>Kind</th>
                    <th>Window</th>
                    <th>RoE</th>
                    <th>Scope</th>
                    <th>Findings</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {data.map((e) => (
                    <tr key={e.id}>
                      <td>
                        <span className="idn">{e.name}</span>
                        <div style={{ color: "var(--tx-faint)", fontSize: 12, marginTop: 2 }}>{e.status}</div>
                      </td>
                      <td><span className="kindtag">{e.kind}</span></td>
                      <td style={{ color: "var(--tx-dim)", fontSize: 12.5 }}>{e.window}</td>
                      <td><RoeTrack level={e.roe_level} /></td>
                      <td className="mono" style={{ color: "var(--tx-dim)" }}>
                        {e.includes} in · {e.excludes} ex
                      </td>
                      <td className="mono">{e.findings}</td>
                      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                        <button className="btn ghost" onClick={() => setScopeFor(e)}>
                          <Plus size={13} /> Set scope
                        </button>{" "}
                        <button
                          className="btn"
                          disabled={e.includes === 0}
                          title={e.includes === 0 ? "Set an authorized scope first" : "Dispatch a gated active-plane job"}
                          onClick={() => setEngageFor(e)}
                        >
                          <Swords size={13} /> Engage
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          }
        </Resolved>
      </div>

      {scopeFor && (
        <ScopeDrawer
          engagement={scopeFor}
          onClose={() => setScopeFor(null)}
          onSaved={() => {
            setScopeFor(null);
            q.reload();
          }}
        />
      )}

      {engageFor && (
        <EngageDrawer engagement={engageFor} onClose={() => setEngageFor(null)} />
      )}
    </>
  );
}

// --- Engage drawer: dispatch a gated active-plane job, watch it, approve pauses ---

function JobBadge({ status }: { status: JobStatus }) {
  const color =
    status === "done"
      ? "#3ecf8e"
      : status === "failed" || status === "canceled"
        ? "#fb5d76"
        : status === "paused_approval"
          ? "#f0a85b"
          : "#5b9df0";
  return <span className="kindtag" style={{ color }}>{status}</span>;
}

interface PipelineStage {
  stage?: string;
  tool?: string;
  status?: string;
  reason?: string;
  requested?: number;
  allowed?: number;
  denied?: number;
  observations?: number;
  findings?: number;
  considered?: number;
  modules?: string[];
  ran?: boolean;
  returncode?: number | null;
}

function asNumber(v: unknown): number {
  return typeof v === "number" && Number.isFinite(v) ? v : 0;
}

function pipeline(stats: Record<string, unknown>): PipelineStage[] {
  const p = stats.pipeline;
  return Array.isArray(p) ? p.filter((x): x is PipelineStage => !!x && typeof x === "object") : [];
}

function JobStats({ job }: { job: Job }) {
  const stages = pipeline(job.stats);
  const observations = asNumber(job.stats.observations);
  const findings = asNumber(job.stats.findings);

  return (
    <div style={{ marginTop: 8 }}>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", fontSize: 11.5, color: "var(--tx-dim)" }}>
        {job.agent_id && <span className="mono">agent {job.agent_id}</span>}
        <span className="mono">updated {job.updated_at}</span>
        <span className="mono">{observations} obs</span>
        <span className="mono">{findings} findings</span>
      </div>
      {stages.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 8 }}>
          {stages.map((s, idx) => (
            <div
              key={`${s.stage ?? s.tool ?? "stage"}-${idx}`}
              style={{
                border: "1px solid var(--line)",
                borderRadius: 8,
                padding: "7px 8px",
                background: "rgba(255,255,255,.025)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                <span className="mono" style={{ fontSize: 11.5, color: "var(--tx)" }}>
                  {s.stage ?? s.tool ?? "stage"}
                  {s.tool && s.tool !== s.stage ? ` / ${s.tool}` : ""}
                </span>
                <span className="mono" style={{ fontSize: 11, color: s.status === "skipped" ? "var(--tx-faint)" : "var(--tx-dim)" }}>
                  {s.status ?? (s.ran === false ? "not run" : s.returncode === 0 ? "ok" : s.returncode == null ? "" : `rc ${s.returncode}`)}
                </span>
              </div>
              <div className="mono" style={{ fontSize: 11, color: "var(--tx-faint)", marginTop: 4 }}>
                {s.modules?.length ? `modules ${s.modules.join(", ")} · ` : ""}
                {s.requested != null ? `${s.requested} requested · ` : ""}
                {s.considered != null ? `${s.considered} considered · ` : ""}
                {s.allowed != null ? `${s.allowed} allowed · ` : ""}
                {s.denied != null ? `${s.denied} denied · ` : ""}
                {s.observations != null ? `${s.observations} obs · ` : ""}
                {s.findings != null ? `${s.findings} findings` : ""}
                {s.reason ? s.reason : ""}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function EngageDrawer({
  engagement,
  onClose,
}: {
  engagement: EngagementSummary;
  onClose: () => void;
}) {
  const q = useApi<Job[]>(`/api/engagements/${engagement.id}/jobs`, []);
  const [kind, setKind] = useState<JobKind>("recon");
  const [runExploit, setRunExploit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const jobs = q.data ?? [];
  const latest = jobs[0];
  const live = !!latest && LIVE_STATUSES.includes(latest.status);

  // Poll while a job is live so status / pause-for-approval / findings surface.
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => q.reload(), 4000);
    return () => clearInterval(t);
  }, [live, q]);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try {
      await fn();
      q.reload();
    } catch (e) {
      setErr(e instanceof ApiError ? `${e.message}${e.hint ? ` — ${e.hint}` : ""}` : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Drawer
      icon={Swords}
      iconColor="#f0a85b"
      title="Engage — dispatch active-plane job"
      subtitle={<span className="mono">{engagement.name}</span>}
      onClose={onClose}
    >
      <p style={{ fontSize: 12.5, color: "var(--tx-faint)", marginTop: 0 }}>
        Dispatches a gated job to the active plane. Every target is re-checked against the
        authorized scope ({engagement.includes} in scope) before any tool runs; high/critical
        findings pause here for your approval. Findings &amp; the audit trail stream into their views.
      </p>

      <div className="section-t">Job type</div>
      <div className="chips">
        {(["recon", "validate", "exploit", "full"] as JobKind[]).map((k) => (
          <button key={k} className={"chip" + (kind === k ? " on" : "")} onClick={() => setKind(k)}>
            {k}
          </button>
        ))}
      </div>

      <label style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 14, fontSize: 13 }}>
        <input type="checkbox" checked={runExploit} onChange={(e) => setRunExploit(e.target.checked)} />
        Run exploitation stage <span style={{ color: "var(--tx-faint)" }}>(RoE-gated; destructive/DoS stay off)</span>
      </label>

      <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
        <button
          className="btn"
          disabled={busy || live}
          onClick={() =>
            run(() =>
              apiPost<Job>(`/api/engagements/${engagement.id}/engage`, { kind, run_exploit: runExploit }),
            )
          }
        >
          <Swords size={14} /> {busy ? "…" : live ? "Job in progress" : "Engage"}
        </button>
        <button className="btn ghost" onClick={onClose} disabled={busy}>
          Close
        </button>
      </div>

      {err && (
        <p role="alert" style={{ color: "var(--crit, #fb5d76)", fontSize: 12.5, marginTop: 14 }}>{err}</p>
      )}

      <div className="section-t" style={{ marginTop: 22 }}>Jobs</div>
      <Resolved q={q} loadingLabel="Loading jobs…">
        {(data) =>
          data.length === 0 ? (
            <Empty icon={Swords} h="No jobs yet" p="Engage to dispatch the first gated job." />
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {data.map((j) => (
                <div key={j.id} className="panel" style={{ padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="mono" style={{ fontSize: 12.5 }}>
                      {j.kind}
                      {j.run_exploit ? " · +exploit" : ""}
                    </span>
                    <JobBadge status={j.status} />
                  </div>
                  <JobStats job={j} />
                  {j.status === "paused_approval" && (
                    <div style={{ marginTop: 10 }}>
                      <p style={{ fontSize: 12.5, color: "var(--crit, #fb5d76)", margin: "0 0 8px" }}>
                        ⏸ {j.paused_reason ?? "Awaiting your approval"}
                      </p>
                      <div style={{ display: "flex", gap: 8 }}>
                        <button className="btn" disabled={busy} onClick={() => run(() => apiPost<Job>(`/api/jobs/${j.id}/approve`, {}))}>
                          Approve &amp; continue
                        </button>
                        <button className="btn ghost" disabled={busy} onClick={() => run(() => apiPost<Job>(`/api/jobs/${j.id}/cancel`, {}))}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                  {(["queued", "claimed", "running", "approved"] as JobStatus[]).includes(j.status) && (
                    <div style={{ marginTop: 10 }}>
                      <button className="btn ghost" disabled={busy} onClick={() => run(() => apiPost<Job>(`/api/jobs/${j.id}/cancel`, {}))}>
                        Cancel job
                      </button>
                    </div>
                  )}
                  {j.error && (
                    <p style={{ fontSize: 12, color: "var(--crit, #fb5d76)", marginTop: 6 }}>{j.error}</p>
                  )}
                </div>
              ))}
            </div>
          )
        }
      </Resolved>
    </Drawer>
  );
}

function RoeTrack({ level }: { level: number }) {
  return (
    <span className="roe-track" title={`RoE level ${level} / 4`}>
      {[0, 1, 2, 3, 4].map((i) => (
        <i key={i} className={i < level ? "f" : ""} style={{ width: 18, height: 6 }} />
      ))}
    </span>
  );
}

const TEST_TYPES = ["recon_active", "web_owasp", "auth_probe", "network_scan", "exploitation"];

function ScopeDrawer({
  engagement,
  onClose,
  onSaved,
}: {
  engagement: EngagementSummary;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [sourceKind, setSourceKind] = useState<ScopeSourceKind>(
    engagement.kind.toLowerCase().includes("bounty") ? "bounty_policy" : "client_letter",
  );
  const [inScope, setInScope] = useState("");
  const [outScope, setOutScope] = useState("");
  const [tests, setTests] = useState<string[]>(["recon_active", "web_owasp"]);
  const [rate, setRate] = useState("120");
  const [roeLevel, setRoeLevel] = useState(engagement.roe_level);
  const [roeText, setRoeText] = useState(engagement.roe_text ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
  const toggleTest = (t: string) =>
    setTests((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));

  const submit = async () => {
    const includes = lines(inScope);
    const excludes = lines(outScope);
    if (includes.length === 0) {
      setErr("Add at least one in-scope target.");
      return;
    }
    const rpm = rate.trim() ? Number(rate) : undefined;

    let form: Record<string, unknown>;
    if (sourceKind === "client_letter") {
      form = {
        in_scope: includes,
        out_of_scope: excludes,
        allowed_test_types: tests,
        max_requests_per_minute: rpm,
      };
    } else {
      form = {
        scope: [
          ...includes.map((a) => ({ asset_identifier: a, eligible: true })),
          ...excludes.map((a) => ({ asset_identifier: a, eligible: false })),
        ],
        permitted_tests: tests,
        max_requests_per_minute: rpm,
      };
    }

    const body: ScopeSubmission = {
      source_kind: sourceKind,
      form,
      roe_level: roeLevel,
      roe_text: roeText || null,
    };

    setBusy(true);
    setErr(null);
    try {
      await apiPost<EngagementSummary>(`/api/engagements/${engagement.id}/scope`, body);
      onSaved();
    } catch (e) {
      setErr(e instanceof ApiError ? `${e.message}${e.hint ? ` — ${e.hint}` : ""}` : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Drawer
      icon={ShieldCheck}
      iconColor="#3ecf8e"
      title="Set authorized scope"
      subtitle={<span className="mono">{engagement.name}</span>}
      onClose={onClose}
    >
      <p style={{ fontSize: 12.5, color: "var(--tx-faint)", marginTop: 0 }}>
        Transcribe the signed authorization. This replaces the engagement's current
        active scope and takes effect immediately at the gate.
      </p>

      <div className="section-t">Source</div>
      <div className="chips">
        {(["client_letter", "bounty_policy"] as ScopeSourceKind[]).map((k) => (
          <button
            key={k}
            className={"chip" + (sourceKind === k ? " on" : "")}
            onClick={() => setSourceKind(k)}
          >
            {k === "client_letter" ? "Client letter" : "Bounty policy"}
          </button>
        ))}
      </div>

      <div className="section-t">In scope (one per line)</div>
      <textarea
        className="ta"
        rows={4}
        value={inScope}
        onChange={(e) => setInScope(e.target.value)}
        placeholder={"*.acme.com\n203.0.113.0/24"}
      />

      <div className="section-t">Out of scope (exclusions win)</div>
      <textarea
        className="ta"
        rows={3}
        value={outScope}
        onChange={(e) => setOutScope(e.target.value)}
        placeholder={"payments.acme.com"}
      />

      <div className="section-t">Allowed test types</div>
      <div className="chips">
        {TEST_TYPES.map((t) => (
          <button
            key={t}
            className={"chip" + (tests.includes(t) ? " on" : "")}
            onClick={() => toggleTest(t)}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="section-t">Rate limit (req/min)</div>
      <input
        className="ta"
        value={rate}
        onChange={(e) => setRate(e.target.value.replace(/[^0-9]/g, ""))}
        inputMode="numeric"
        placeholder="120"
      />

      <div className="section-t">RoE level — the potency dial</div>
      <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
        <input
          type="range"
          min={0}
          max={4}
          value={roeLevel}
          onChange={(e) => setRoeLevel(Number(e.target.value))}
          style={{ flex: 1 }}
        />
        <span className="mono" style={{ width: 18, textAlign: "right" }}>{roeLevel}</span>
      </div>
      <input
        className="ta"
        style={{ marginTop: 8 }}
        value={roeText}
        onChange={(e) => setRoeText(e.target.value)}
        placeholder="e.g. Aggressive · automated exploitation on · destructive off"
      />

      {err && (
        <p role="alert" style={{ color: "var(--crit, #fb5d76)", fontSize: 12.5, marginTop: 14 }}>{err}</p>
      )}

      <div style={{ display: "flex", gap: 10, marginTop: 18 }}>
        <button className="btn" onClick={submit} disabled={busy}>
          <ShieldCheck size={14} /> {busy ? "Saving…" : "Save scope"}
        </button>
        <button className="btn ghost" onClick={onClose} disabled={busy}>
          Cancel
        </button>
      </div>
    </Drawer>
  );
}
