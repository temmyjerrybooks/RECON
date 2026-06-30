// Reports — client/program-ready deliverables (Phase 8 output). The list shows
// metadata; opening one fetches the rendered Markdown body for preview/download.
// Both roles (RLS scopes a client to its own engagement's reports).
import { useState } from "react";
import { Download, FileText, ScrollText } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { Drawer, Empty, ErrorState, Loading, Resolved } from "@/components/primitives";
import type { ReportDetail, ReportSummary } from "@/lib/types";

export function Reports() {
  const { engagementId } = useSession();
  const q = useApi<ReportSummary[]>("/api/reports?limit=100", [engagementId]);
  const [openId, setOpenId] = useState<string | null>(null);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Reports</h1>
          <p>Client- and program-ready deliverables generated from findings and evidence.</p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <ScrollText size={15} color="#9b8cff" />
          <h3>Generated reports</h3>
        </div>
        <Resolved q={q} loadingLabel="Loading reports…">
          {(data) =>
            data.length === 0 ? (
              <Empty
                icon={FileText}
                h="No reports yet"
                p="Generated deliverables appear here once a report is produced from findings."
              />
            ) : (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Report</th>
                    <th>Findings</th>
                    <th>Format</th>
                    <th>Generated</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((r) => (
                    <tr className="row" key={r.id} onClick={() => setOpenId(r.id)}>
                      <td>
                        <span className="idn">{r.code}</span>
                        <div style={{ color: "var(--tx-dim)", fontSize: 12.5, marginTop: 2 }}>{r.title}</div>
                      </td>
                      <td className="mono">{r.finding_count}</td>
                      <td>
                        <span className="kindtag">{r.format}</span>
                      </td>
                      <td style={{ color: "var(--tx-faint)" }}>{r.generated_at}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          }
        </Resolved>
      </div>

      {openId && <ReportDrawer id={openId} onClose={() => setOpenId(null)} />}
    </>
  );
}

function ReportDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const q = useApi<ReportDetail>(`/api/reports/${id}`, [id]);

  const download = () => {
    if (!q.data?.body) return;
    const blob = new Blob([q.data.body], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${q.data.code}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Drawer
      icon={ScrollText}
      iconColor="#9b8cff"
      title={q.data?.title ?? "Report"}
      subtitle={q.data ? <span className="mono">{q.data.code} · {q.data.finding_count} findings</span> : undefined}
      onClose={onClose}
    >
      {q.loading ? (
        <Loading label="Loading report…" />
      ) : q.error ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.data ? (
        <Loading label="Loading report…" />
      ) : (
        <>
          <button className="btn" onClick={download} disabled={!q.data.body} style={{ marginBottom: 16 }}>
            <Download size={14} /> Download Markdown
          </button>
          {q.data.body ? (
            <pre
              className="mono"
              style={{
                fontSize: 11.5,
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                background: "var(--ink-800)",
                border: "1px solid var(--line)",
                borderRadius: 8,
                padding: 14,
                color: "var(--tx-dim)",
                lineHeight: 1.55,
              }}
            >
              {q.data.body}
            </pre>
          ) : (
            <Empty icon={FileText} h="No body stored" p="This report has metadata only; regenerate it to store the rendered body." />
          )}
        </>
      )}
    </Drawer>
  );
}
