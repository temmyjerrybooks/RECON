// Small, reusable presentational primitives shared across views. These reproduce
// the helpers from the reference mock (Sev, Conf, Kpi, Empty) plus the loading
// and error states the production app needs.
import { useEffect, type ComponentType, type ReactNode } from "react";
import { AlertTriangle, RefreshCw, X } from "lucide-react";

import { SEVERITY_COLOR } from "@/lib/palette";
import type { ApiError } from "@/lib/api";
import type { SeverityName } from "@/lib/types";

type IconType = ComponentType<{ size?: number | string; color?: string }>;

export function Sev({ s }: { s: SeverityName }) {
  const c = SEVERITY_COLOR[s];
  return (
    <span className="sev" style={{ color: c, background: c + "1f" }}>
      <span className="d" style={{ background: c }} /> {s}
    </span>
  );
}

export function Conf({ v }: { v: number }) {
  return (
    <span className="conf">
      <span className="bar">
        <i style={{ width: Math.max(0, Math.min(1, v)) * 100 + "%" }} />
      </span>
      <span className="n">{v.toFixed(2)}</span>
    </span>
  );
}

export function Kpi({
  ic: I,
  col,
  v,
  k,
  d,
  up,
}: {
  ic: IconType;
  col: string;
  v: ReactNode;
  k: string;
  d?: string | null;
  up?: boolean | null;
}) {
  return (
    <div className="kpi">
      <div className="ic" style={{ background: col + "1c", color: col }}>
        <I size={18} />
      </div>
      {d && <div className={"d " + (up ? "up" : "dn")}>{d}</div>}
      <div className="v">{v}</div>
      <div className="k">{k}</div>
    </div>
  );
}

export function Empty({ icon: I, h, p }: { icon: IconType; h: string; p: string }) {
  return (
    <div className="empty">
      <div className="ic">
        <I size={22} />
      </div>
      <h4>{h}</h4>
      <p style={{ maxWidth: 320, fontSize: 13 }}>{p}</p>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <div className="ic skeleton" />
      <h4>{label}</h4>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError; onRetry?: () => void }) {
  return (
    <div className="state err" role="alert">
      <div className="ic">
        <AlertTriangle size={22} />
      </div>
      <h4>Couldn’t load this</h4>
      <p style={{ maxWidth: 360, fontSize: 13 }}>
        {error.message}
        {error.hint ? ` — ${error.hint}` : ""}
      </p>
      {onRetry && (
        <button className="btn" style={{ marginTop: 14 }} onClick={onRetry}>
          <RefreshCw size={14} /> Retry
        </button>
      )}
    </div>
  );
}

// Right-side drawer (scrim + panel). Closes on Escape and on scrim click. The
// header carries an icon, a title/subtitle, and a close button; children fill the
// scrollable body.
export function Drawer({
  icon: I,
  iconColor,
  title,
  subtitle,
  onClose,
  children,
}: {
  icon: IconType;
  iconColor?: string;
  title: ReactNode;
  subtitle?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : "Details"}>
        <div className="drawer-h">
          <div className="ic" style={{ background: (iconColor ?? "#5b9df0") + "1c", color: iconColor ?? "#5b9df0", width: 34, height: 34, borderRadius: 9, display: "grid", placeItems: "center" }}>
            <I size={17} />
          </div>
          <div>
            <h3 style={{ margin: 0, fontSize: 15 }}>{title}</h3>
            {subtitle && <div className="sub" style={{ marginTop: 2 }}>{subtitle}</div>}
          </div>
          <button className="x" onClick={onClose} aria-label="Close">
            <X size={15} />
          </button>
        </div>
        <div className="drawer-b">{children}</div>
      </aside>
    </>
  );
}

// Convenience wrapper: render children only once a query has resolved.
export function Resolved<T>({
  q,
  children,
  loadingLabel,
}: {
  q: { data: T | null; error: ApiError | null; loading: boolean; reload: () => void };
  children: (data: T) => ReactNode;
  loadingLabel?: string;
}) {
  if (q.loading) return <Loading label={loadingLabel} />;
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  if (q.data == null) return <Loading label={loadingLabel} />;
  return <>{children(q.data)}</>;
}
