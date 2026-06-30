// Findings — confirmed, evidence-backed, risk-ranked issues (Phase 6/7 output).
// Both roles read them; RLS scopes a client to its own engagement. THE WALL:
// these are validated findings, NOT triage hypotheses. Evidence is redacted at
// write time, so the drawer can show it safely.
import { useMemo, useState } from "react";
import { FileWarning, ShieldAlert, ShieldCheck } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { SCORE_COLOR } from "@/lib/palette";
import { Drawer, Empty, Resolved, Sev } from "@/components/primitives";
import type { Finding, SeverityName } from "@/lib/types";

const SEV_ORDER: Record<SeverityName, number> = {
  Critical: 0,
  High: 1,
  Medium: 2,
  Low: 3,
  Info: 4,
};
const STATUS_LABEL: Record<string, string> = {
  open: "Open",
  triaged: "Triaged",
  validated: "Validated",
  reported: "Reported",
  resolved: "Resolved",
};
const FILTERS: { key: "all" | "open"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "open", label: "Open" },
];

export function Findings() {
  const { engagementId } = useSession();
  const [scope, setScope] = useState<"all" | "open">("all");
  const path = `/api/findings?limit=200${scope === "open" ? "&open_only=true" : ""}`;
  const q = useApi<Finding[]>(path, [engagementId, scope]);
  const [active, setActive] = useState<Finding | null>(null);

  const rows = useMemo(() => {
    const data = q.data ?? [];
    return [...data].sort(
      (a, b) =>
        (b.risk_score ?? -1) - (a.risk_score ?? -1) ||
        SEV_ORDER[a.severity] - SEV_ORDER[b.severity] ||
        a.code.localeCompare(b.code),
    );
  }, [q.data]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Findings</h1>
          <p>Confirmed, evidence-backed issues — risk-ranked. Validated, not hypotheses.</p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <ShieldAlert size={15} color="#fb5d76" />
          <h3>Findings</h3>
          <span className="sub">· ranked by risk</span>
          <div className="spacer" />
          <div className="chips">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                className={"chip" + (scope === f.key ? " on" : "")}
                onClick={() => setScope(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <Resolved q={q} loadingLabel="Loading findings…">
          {() =>
            rows.length === 0 ? (
              <Empty
                icon={ShieldCheck}
                h="No findings"
                p="Confirmed, evidence-backed issues appear here once exploitation validates them."
              />
            ) : (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Risk</th>
                    <th>Severity</th>
                    <th>Finding</th>
                    <th>Asset</th>
                    <th>Status</th>
                    <th>Seen</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((f) => (
                    <tr className="row" key={f.id} onClick={() => setActive(f)}>
                      <td>
                        <RiskPill score={f.risk_score} band={f.risk_band} />
                      </td>
                      <td>
                        <Sev s={f.severity} />
                      </td>
                      <td>
                        <span className="idn">{f.code}</span>
                        <div style={{ color: "var(--tx-dim)", fontSize: 12.5, marginTop: 2 }}>
                          {f.title}
                          {f.occurrences > 1 && (
                            <span style={{ color: "var(--tx-faint)" }}> · ×{f.occurrences}</span>
                          )}
                        </div>
                      </td>
                      <td className="mono" style={{ color: "var(--tx-dim)" }}>{f.asset}</td>
                      <td>
                        <span className="kindtag">{STATUS_LABEL[f.status] ?? f.status}</span>
                      </td>
                      <td style={{ color: "var(--tx-faint)" }}>{f.found_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          }
        </Resolved>
      </div>

      {active && (
        <Drawer
          icon={ShieldAlert}
          iconColor={active.risk_band ? SCORE_COLOR[active.risk_band] : "#fb5d76"}
          title={active.title}
          subtitle={<span className="mono">{active.code} · {active.asset}</span>}
          onClose={() => setActive(null)}
        >
          <dl className="dl">
            <dt>Severity</dt>
            <dd><Sev s={active.severity} /></dd>
            <dt>Risk score</dt>
            <dd>{active.risk_score ?? "—"}{active.risk_band ? ` (${active.risk_band})` : ""}</dd>
            <dt>Status</dt>
            <dd>{STATUS_LABEL[active.status] ?? active.status}</dd>
            <dt>Validated</dt>
            <dd>{active.validated ? "yes" : "no"}</dd>
            <dt>Module</dt>
            <dd>{active.module ?? "manual"}</dd>
            <dt>Occurrences</dt>
            <dd>{active.occurrences}</dd>
            <dt>First seen</dt>
            <dd>{active.found_at}</dd>
          </dl>

          {active.risk_rationale && (
            <>
              <div className="section-t">Why this score</div>
              <p style={{ fontSize: 13, color: "var(--tx-dim)" }}>{active.risk_rationale}</p>
            </>
          )}

          <div className="section-t">Evidence (secrets redacted)</div>
          {Object.keys(active.evidence ?? {}).length === 0 ? (
            <p style={{ fontSize: 13, color: "var(--tx-faint)" }}>No structured evidence attached.</p>
          ) : (
            <pre
              className="mono"
              style={{
                fontSize: 11.5,
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                background: "var(--ink-800)",
                border: "1px solid var(--line)",
                borderRadius: 8,
                padding: 12,
                color: "var(--tx-dim)",
              }}
            >
              {JSON.stringify(active.evidence, null, 2)}
            </pre>
          )}

          <div className="section-t">Reproduction</div>
          <p style={{ fontSize: 13, color: "var(--tx-faint)" }}>
            {active.has_reproduction ? (
              <span style={{ display: "inline-flex", gap: 6, alignItems: "center", color: "var(--tx-dim)" }}>
                <FileWarning size={14} /> Operator-authored steps are included in the generated report.
              </span>
            ) : (
              "No operator reproduction recorded yet — documented in the report, never auto-generated."
            )}
          </p>
        </Drawer>
      )}
    </>
  );
}

function RiskPill({ score, band }: { score?: number | null; band?: Finding["risk_band"] }) {
  if (score == null) return <span style={{ color: "var(--tx-faint)" }}>—</span>;
  const col = band ? SCORE_COLOR[band] : "#8593a3";
  return (
    <span
      className="score"
      style={{ color: col, borderColor: col + "55", background: col + "12" }}
    >
      {score}
    </span>
  );
}
