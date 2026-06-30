// Overview — the live situational picture. Every panel is independently wired to
// the backend with its own loading / error / empty state, so one slow or failing
// endpoint never blanks the page.
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ChevronRight,
  Dot,
  GitCompareArrows,
  ListChecks,
  Network,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { CHANGE_TAG, SCORE_COLOR, SEVERITY_COLOR } from "@/lib/palette";
import { Empty, ErrorState, Kpi, Loading, Resolved } from "@/components/primitives";
import type {
  ChangeEvent,
  OverviewKpis,
  SeveritySlice,
  SurfacePoint,
  TriageSignal,
} from "@/lib/types";

export function Overview() {
  const { viewRole, engagementId } = useSession();
  const isClient = viewRole === "client";
  const navigate = useNavigate();

  const kpis = useApi<OverviewKpis>("/api/overview/kpis", [engagementId]);
  const surface = useApi<SurfacePoint[]>("/api/surface/timeseries", [engagementId]);
  const sev = useApi<SeveritySlice[]>("/api/findings/severity-distribution", [engagementId]);
  const changes = useApi<ChangeEvent[]>("/api/changes?limit=4", [engagementId]);
  // Triage is operator-only data — don't even fetch it as a client (would 403).
  const triage = useApi<TriageSignal[]>(
    isClient ? null : "/api/triage?limit=3",
    [engagementId, isClient],
  );

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <p>Live situational picture for your authorized engagement.</p>
        </div>
      </div>

      {/* KPIs */}
      {kpis.loading ? (
        <div className="kpis">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="kpi skeleton" style={{ height: 96 }} />
          ))}
        </div>
      ) : kpis.error ? (
        <div className="panel" style={{ marginBottom: 18 }}>
          <ErrorState error={kpis.error} onRetry={kpis.reload} />
        </div>
      ) : (
        kpis.data && (
          <div className="kpis">
            <Kpi
              ic={Network}
              col="#5b9df0"
              v={kpis.data.assets_tracked.value}
              k="Assets tracked"
              d={kpis.data.assets_tracked.delta}
              up={kpis.data.assets_tracked.up}
            />
            <Kpi
              ic={Sparkles}
              col="#3ecf8e"
              v={kpis.data.new_surface_7d.value}
              k="New surface (7d)"
              d={kpis.data.new_surface_7d.delta}
              up={kpis.data.new_surface_7d.up}
            />
            <Kpi
              ic={ShieldAlert}
              col="#fb5d76"
              v={kpis.data.open_findings.value}
              k="Open findings"
              d={kpis.data.open_findings.delta ?? kpis.data.open_findings.note}
              up={kpis.data.open_findings.up}
            />
            <Kpi
              ic={Activity}
              col="#f4c14b"
              v={kpis.data.active_engagements.value}
              k="Active engagements"
            />
          </div>
        )
      )}

      {/* surface + severity */}
      <div className="grid2" style={{ marginBottom: 16 }}>
        <div className="panel">
          <div className="panel-h">
            <Network size={15} color="#5b9df0" />
            <h3>Attack surface over time</h3>
            <span className="sub">· authorized scope</span>
            <div className="spacer" />
            <span className="dotline">
              <span style={{ width: 7, height: 7, borderRadius: 9, background: "#5b9df0" }} /> Total
            </span>
            <span className="dotline" style={{ marginLeft: 12 }}>
              <span style={{ width: 7, height: 7, borderRadius: 9, background: "#3ecf8e" }} /> New
            </span>
          </div>
          <div style={{ padding: "16px 10px 10px", height: 248 }}>
            <Resolved q={surface} loadingLabel="Loading surface history…">
              {(data) =>
                data.length === 0 ? (
                  <Empty icon={Network} h="No surface history yet" p="Run a passive collector to populate the attack surface." />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data} margin={{ top: 6, right: 14, left: -18, bottom: 0 }}>
                      <defs>
                        <linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#5b9df0" stopOpacity={0.35} />
                          <stop offset="100%" stopColor="#5b9df0" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="gn" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#3ecf8e" stopOpacity={0.3} />
                          <stop offset="100%" stopColor="#3ecf8e" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid stroke="rgba(150,168,189,.08)" vertical={false} />
                      <XAxis dataKey="bucket" stroke="#5f6f7e" fontSize={11} tickLine={false} axisLine={false} />
                      <YAxis stroke="#5f6f7e" fontSize={11} tickLine={false} axisLine={false} />
                      <Tooltip content={<ChartTip />} />
                      <Area type="monotone" name="Assets" dataKey="assets" stroke="#5b9df0" strokeWidth={2} fill="url(#ga)" />
                      <Area type="monotone" name="New" dataKey="new" stroke="#3ecf8e" strokeWidth={2} fill="url(#gn)" />
                    </AreaChart>
                  </ResponsiveContainer>
                )
              }
            </Resolved>
          </div>
        </div>

        <div className="panel">
          <div className="panel-h">
            <ShieldAlert size={15} color="#fb5d76" />
            <h3>Findings by severity</h3>
          </div>
          <div style={{ display: "flex", alignItems: "center", padding: "10px 8px", height: 248 }}>
            <Resolved q={sev} loadingLabel="Loading findings…">
              {(data) => {
                const total = data.reduce((a, s) => a + s.count, 0);
                if (total === 0)
                  return <Empty icon={ShieldAlert} h="No findings yet" p="Confirmed, evidence-backed issues will appear here." />;
                return (
                  <>
                    <ResponsiveContainer width="55%" height="100%">
                      <PieChart>
                        <Pie data={data} dataKey="count" nameKey="severity" innerRadius={48} outerRadius={76} paddingAngle={3} stroke="none">
                          {data.map((e) => (
                            <Cell key={e.severity} fill={SEVERITY_COLOR[e.severity]} />
                          ))}
                        </Pie>
                        <Tooltip content={<ChartTip />} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div style={{ flex: 1, paddingRight: 8 }}>
                      {data.map((s) => (
                        <div key={s.severity} style={{ display: "flex", alignItems: "center", gap: 9, padding: "7px 0", fontSize: 13 }}>
                          <span style={{ width: 8, height: 8, borderRadius: 2, background: SEVERITY_COLOR[s.severity] }} />
                          <span style={{ color: "var(--tx-dim)" }}>{s.severity}</span>
                          <span className="mono" style={{ marginLeft: "auto", color: "var(--tx)" }}>{s.count}</span>
                        </div>
                      ))}
                    </div>
                  </>
                );
              }}
            </Resolved>
          </div>
        </div>
      </div>

      {/* changes + triage */}
      <div className="grid2">
        <div className="panel">
          <div className="panel-h">
            <GitCompareArrows size={15} color="#6dc2ff" />
            <h3>Recent changes</h3>
            <div className="spacer" />
            <button className="link" onClick={() => navigate("/changes")}>
              Open feed <ChevronRight size={13} />
            </button>
          </div>
          <Resolved q={changes} loadingLabel="Loading changes…">
            {(data) =>
              data.length === 0 ? (
                <Empty icon={GitCompareArrows} h="No recent changes" p="Nothing has entered or left your surface in the current window." />
              ) : (
                <div className="feed">
                  {data.map((c) => {
                    const tag = CHANGE_TAG[c.type] ?? { label: c.type.toUpperCase(), cls: "t-chg" };
                    return (
                      <div className="fitem" key={c.id}>
                        <span className={"ftag " + tag.cls}>{tag.label}</span>
                        <div className="body">
                          <div className="ttl">
                            {c.title} · <b>{c.asset}</b>
                          </div>
                          <div className="mt">
                            <span>{c.source}</span>
                            <Dot size={12} />
                            <span>{c.at}</span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )
            }
          </Resolved>
        </div>

        {!isClient && (
          <div className="panel">
            <div className="panel-h">
              <ListChecks size={15} color="#f4c14b" />
              <h3>Top triage</h3>
              <div className="spacer" />
              <button className="link" onClick={() => navigate("/triage")}>
                Triage queue <ChevronRight size={13} />
              </button>
            </div>
            {triage.loading ? (
              <Loading label="Loading triage…" />
            ) : triage.error ? (
              <ErrorState error={triage.error} onRetry={triage.reload} />
            ) : !triage.data || triage.data.length === 0 ? (
              <Empty icon={ListChecks} h="Triage queue empty" p="Ranked signals appear here as the intel engine scores new surface." />
            ) : (
              <div>
                {triage.data.map((t) => (
                  <div className="tri" key={t.id}>
                    <div
                      className="score"
                      style={{
                        color: SCORE_COLOR[t.severity_class],
                        borderColor: SCORE_COLOR[t.severity_class] + "55",
                        background: SCORE_COLOR[t.severity_class] + "12",
                      }}
                    >
                      {t.signal}
                    </div>
                    <div className="meat">
                      <div className="h">{t.headline}</div>
                      <div className="a mono">{t.asset}</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </>
  );
}

interface TipProps {
  active?: boolean;
  label?: string | number;
  payload?: { name?: string; value?: number | string; color?: string }[];
}
function ChartTip({ active, payload, label }: TipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{ background: "#0c1420", border: "1px solid rgba(150,168,189,.22)", borderRadius: 9, padding: "9px 12px", fontSize: 12 }}>
      <div style={{ color: "#5f6f7e", fontSize: 10, letterSpacing: 1, textTransform: "uppercase", marginBottom: 5 }}>{label}</div>
      {payload.map((p, i) => (
        <div key={i} className="mono" style={{ color: p.color, fontSize: 12 }}>
          {p.name}: {p.value}
        </div>
      ))}
    </div>
  );
}
