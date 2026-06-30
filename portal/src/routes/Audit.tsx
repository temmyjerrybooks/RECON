// Audit log — the append-only record of every consequential decision (scope
// allows AND denies, test launches, scope changes, report actions). This is the
// evidence that each action was authorized (§1.C — the legal shield).
//
// Operator-only: guarded cosmetically here AND server-side (require_operator + the
// RLS read policy). The 001 trigger guarantees these rows were never mutated.
import { useState } from "react";
import { CheckCircle2, ScrollText, ShieldX } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { Empty, Resolved } from "@/components/primitives";
import type { AuditEntry } from "@/lib/types";

const FILTERS: { key: "all" | "allow" | "deny"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "allow", label: "Allows" },
  { key: "deny", label: "Denies" },
];

export function Audit() {
  const { engagementId } = useSession();
  const [filter, setFilter] = useState<"all" | "allow" | "deny">("all");
  const path = `/api/audit?limit=200${filter === "all" ? "" : `&decision=${filter}`}`;
  const q = useApi<AuditEntry[]>(path, [engagementId, filter]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Audit log</h1>
          <p>
            Append-only record of every scope decision. This is the evidence that each
            action was authorized.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <ScrollText size={15} color="#3ecf8e" />
          <h3>Decisions</h3>
          <span className="sub">· immutable</span>
          <div className="spacer" />
          <div className="chips">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                className={"chip" + (filter === f.key ? " on" : "")}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <Resolved q={q} loadingLabel="Loading audit log…">
          {(data) =>
            data.length === 0 ? (
              <Empty
                icon={ScrollText}
                h="No audit entries"
                p="Every scope decision and test launch is recorded here as the platform acts."
              />
            ) : (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>When</th>
                    <th>Decision</th>
                    <th>Action</th>
                    <th>Target</th>
                    <th>Actor</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((a) => (
                    <tr key={a.id}>
                      <td style={{ color: "var(--tx-faint)", whiteSpace: "nowrap" }}>{a.at}</td>
                      <td><DecisionTag decision={a.decision} /></td>
                      <td>
                        <span className="idn">{a.action}</span>
                        {a.reason && (
                          <div style={{ color: "var(--tx-faint)", fontSize: 12, marginTop: 2 }}>{a.reason}</div>
                        )}
                      </td>
                      <td className="mono" style={{ color: "var(--tx-dim)" }}>{a.target ?? "—"}</td>
                      <td className="mono" style={{ color: "var(--tx-faint)" }}>{a.actor}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          }
        </Resolved>
      </div>
    </>
  );
}

function DecisionTag({ decision }: { decision?: AuditEntry["decision"] }) {
  if (decision === "allow")
    return (
      <span className="sev" style={{ color: "#3ecf8e", background: "#3ecf8e1f" }}>
        <CheckCircle2 size={12} /> allow
      </span>
    );
  if (decision === "deny")
    return (
      <span className="sev" style={{ color: "#fb5d76", background: "#fb5d761f" }}>
        <ShieldX size={12} /> deny
      </span>
    );
  return <span style={{ color: "var(--tx-faint)" }}>—</span>;
}
