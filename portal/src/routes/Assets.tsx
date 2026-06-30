// Asset surface — the living, append-only model of authorized attack surface.
// Every value carries source provenance; the row drawer shows the full
// observation history (what was seen, when, by which source). Both roles (RLS
// scopes assets to the tenant org).
import { useMemo, useState } from "react";
import { Network, Radio } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import { Conf, Drawer, Empty, ErrorState, Loading, Resolved } from "@/components/primitives";
import type { Asset, Observation } from "@/lib/types";

const FILTERS: { key: "all" | "live"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "live", label: "Live only" },
];

export function Assets() {
  const { engagementId } = useSession();
  const [filter, setFilter] = useState<"all" | "live">("all");
  const path = `/api/assets?limit=300${filter === "live" ? "&live=true" : ""}`;
  const q = useApi<Asset[]>(path, [engagementId, filter]);
  const [active, setActive] = useState<Asset | null>(null);

  const rows = useMemo(() => q.data ?? [], [q.data]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Asset surface</h1>
          <p>
            The living, append-only model of authorized attack surface. Every value
            carries source provenance.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-h">
          <Network size={15} color="#5b9df0" />
          <h3>Assets</h3>
          <span className="sub">· {rows.length} tracked</span>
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

        <Resolved q={q} loadingLabel="Loading asset surface…">
          {() =>
            rows.length === 0 ? (
              <Empty
                icon={Network}
                h="No assets tracked"
                p="Run a passive collector to populate the authorized attack surface."
              />
            ) : (
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Asset</th>
                    <th>Kind</th>
                    <th>Sources</th>
                    <th>Confidence</th>
                    <th>State</th>
                    <th>Last seen</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((a) => (
                    <tr className="row" key={a.id} onClick={() => setActive(a)}>
                      <td>
                        <span className="idn">{a.canonical_key}</span>
                        {a.label && (
                          <div style={{ color: "var(--tx-faint)", fontSize: 12, marginTop: 2 }}>{a.label}</div>
                        )}
                      </td>
                      <td>
                        <span className="kindtag">{a.kind}</span>
                      </td>
                      <td style={{ color: "var(--tx-dim)", fontSize: 12.5 }}>
                        {a.sources.length ? a.sources.join(", ") : "—"}
                      </td>
                      <td><Conf v={a.confidence} /></td>
                      <td>
                        <LiveDot live={a.is_live} />
                      </td>
                      <td style={{ color: "var(--tx-faint)" }}>{a.last_seen}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )
          }
        </Resolved>
      </div>

      {active && <AssetDrawer asset={active} onClose={() => setActive(null)} />}
    </>
  );
}

function AssetDrawer({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const q = useApi<Observation[]>(`/api/assets/${asset.id}/observations?limit=100`, [asset.id]);

  return (
    <Drawer
      icon={Network}
      title={asset.canonical_key}
      subtitle={<span className="mono">{asset.kind}</span>}
      onClose={onClose}
    >
      <dl className="dl">
        <dt>Confidence</dt>
        <dd><Conf v={asset.confidence} /></dd>
        <dt>State</dt>
        <dd><LiveDot live={asset.is_live} /></dd>
        <dt>First seen</dt>
        <dd>{asset.first_seen}</dd>
        <dt>Last seen</dt>
        <dd>{asset.last_seen}</dd>
        <dt>Sources</dt>
        <dd>{asset.sources.length ? asset.sources.join(", ") : "—"}</dd>
      </dl>

      {Object.keys(asset.attributes ?? {}).length > 0 && (
        <>
          <div className="section-t">Attributes</div>
          <dl className="dl">
            {Object.entries(asset.attributes).map(([k, v]) => (
              <AttrRow key={k} k={k} v={v} />
            ))}
          </dl>
        </>
      )}

      <div className="section-t">Observation history</div>
      {q.loading ? (
        <Loading label="Loading history…" />
      ) : q.error ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.data || q.data.length === 0 ? (
        <p style={{ fontSize: 13, color: "var(--tx-faint)" }}>No observations recorded.</p>
      ) : (
        <div className="obs">
          {q.data.map((o, i) => (
            <div className="o" key={i}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Radio size={12} color="#5b9df0" />
                <span className="idn">{o.source}</span>
                <span style={{ marginLeft: "auto", color: "var(--tx-faint)", fontSize: 12 }}>{o.observed_at}</span>
              </div>
              {Object.keys(o.attributes ?? {}).length > 0 && (
                <div className="mono" style={{ fontSize: 11.5, color: "var(--tx-dim)", marginTop: 4 }}>
                  {Object.entries(o.attributes)
                    .map(([k, v]) => `${k}=${fmt(v)}`)
                    .join("  ·  ")}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </Drawer>
  );
}

function AttrRow({ k, v }: { k: string; v: unknown }) {
  return (
    <>
      <dt>{k}</dt>
      <dd>{fmt(v)}</dd>
    </>
  );
}

function fmt(v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function LiveDot({ live }: { live: boolean }) {
  const col = live ? "#3ecf8e" : "#8593a3";
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: col, fontSize: 12.5 }}>
      <span style={{ width: 7, height: 7, borderRadius: 9, background: col }} />
      {live ? "live" : "not-live"}
    </span>
  );
}
