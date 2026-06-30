// Triage queue — operator-facing, ranked HYPOTHESES to investigate first.
//
// THE WALL: these are interestingness signals / leads, NOT confirmed findings. The
// header makes that explicit, and CVE-derived rows are labelled as hypotheses with
// a confidence. Confirmation happens later (validation), not here.
//
// Operator-only: guarded cosmetically by <RequireOperator> AND enforced server-side
// (require_operator + RLS). A client principal can't read this even via direct API.
import { useMemo, useState } from "react";
import { FlaskConical, ListChecks, Sparkles } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { SCORE_COLOR } from "@/lib/palette";
import { Empty, ErrorState, Loading } from "@/components/primitives";
import type { ScoreClass, TriageSignal } from "@/lib/types";

const KIND_LABEL: Record<string, string> = {
  fresh_surface: "FRESH SURFACE",
  sensitive_hostname: "SENSITIVE HOST",
  exposed_login: "EXPOSED LOGIN",
  new_tech: "TECH",
  cert_anomaly: "CERT",
  reappeared: "REAPPEARED",
  cve_hypothesis: "CVE HYPOTHESIS",
};

const CLASS_ORDER: Record<ScoreClass, number> = { crit: 0, high: 1, med: 2, low: 3 };
const FILTERS: { key: "all" | ScoreClass; label: string }[] = [
  { key: "all", label: "All" },
  { key: "crit", label: "Critical" },
  { key: "high", label: "High" },
  { key: "med", label: "Medium" },
  { key: "low", label: "Low" },
];

export function Triage() {
  const { engagementId } = useSession();
  const q = useApi<TriageSignal[]>("/api/triage?limit=50", [engagementId]);
  const [filter, setFilter] = useState<"all" | ScoreClass>("all");

  const rows = useMemo(() => {
    const data = q.data ?? [];
    const f = filter === "all" ? data : data.filter((s) => s.severity_class === filter);
    return [...f].sort(
      (a, b) =>
        b.signal - a.signal ||
        CLASS_ORDER[a.severity_class] - CLASS_ORDER[b.severity_class] ||
        a.asset.localeCompare(b.asset),
    );
  }, [q.data, filter]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Triage queue</h1>
          <p>
            Ranked, explainable <b>hypotheses</b> to investigate first — not confirmed
            findings. Confirmation happens during validation.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <ListChecks size={15} color="#f4c14b" />
          <h3>Signals</h3>
          <span className="sub">· ranked by interestingness</span>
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

        {q.loading ? (
          <Loading label="Scoring signals…" />
        ) : q.error ? (
          <ErrorState error={q.error} onRetry={q.reload} />
        ) : rows.length === 0 ? (
          <Empty
            icon={Sparkles}
            h="Triage queue empty"
            p="Ranked signals appear here as the intel engine scores new and changed surface."
          />
        ) : (
          <div>
            {rows.map((t) => (
              <TriageRow key={t.id} t={t} />
            ))}
          </div>
        )}
      </div>
    </>
  );
}

function TriageRow({ t }: { t: TriageSignal }) {
  const col = SCORE_COLOR[t.severity_class];
  const isHypothesis = t.signal_kind === "cve_hypothesis" || t.confidence != null;
  const kindLabel = t.signal_kind ? KIND_LABEL[t.signal_kind] ?? t.signal_kind.toUpperCase() : null;
  return (
    <div className="tri">
      <div
        className="score"
        style={{ color: col, borderColor: col + "55", background: col + "12" }}
      >
        {t.signal}
      </div>
      <div className="meat">
        <div className="h">
          {t.headline}
          {kindLabel && (
            <span
              className="badge"
              style={{
                color: col,
                background: col + "16",
                fontSize: 9.5,
                letterSpacing: 0.6,
                padding: "2px 7px",
              }}
            >
              {isHypothesis && <FlaskConical size={11} />}
              {kindLabel}
            </span>
          )}
        </div>
        <div className="r">{t.rationale}</div>
        <div className="a mono">
          {t.asset}
          {t.confidence != null && (
            <span style={{ color: "var(--tx-faint)", marginLeft: 10 }}>
              hypothesis · {Math.round(t.confidence * 100)}% confidence
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
