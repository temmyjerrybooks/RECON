// Session context — the authenticated principal and the current view role.
//
// SAFETY: nothing here is an authorization boundary. The UI uses `viewRole` only
// to decide what to *show*; the API independently enforces role + tenant on every
// request (Postgres RLS + role checks + the session cookie). An operator may
// PREVIEW the client view; a client principal can never escalate to operator (the
// toggle is hidden and the server would reject it regardless). See api/deps.py.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { apiLogout, setCsrf, useApi } from "@/lib/api";
import { Login } from "@/routes/Login";
import type { Role, SessionInfo } from "@/lib/types";

interface SessionValue {
  principal: SessionInfo;
  /** What the UI is currently rendering as (operator may preview as client). */
  viewRole: Role;
  /** True iff the authenticated principal is actually an operator. */
  canBeOperator: boolean;
  setViewRole: (r: Role) => void;
  /** Engagement the auth bar / data are scoped to (operator may switch). */
  engagementId: string | null;
  setEngagementId: (id: string | null) => void;
  /** Log out: revoke the server session and return to the login screen. */
  logout: () => Promise<void>;
}

const Ctx = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSession must be used within <SessionProvider>");
  return v;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const q = useApi<SessionInfo>("/api/session/me");
  const [viewOverride, setViewOverride] = useState<Role | null>(null);
  const [engOverride, setEngOverride] = useState<string | null | undefined>(undefined);

  const setViewRole = useCallback((r: Role) => setViewOverride(r), []);
  const setEngagementId = useCallback((id: string | null) => setEngOverride(id), []);

  // Keep the api client's CSRF token in sync with the live session.
  useEffect(() => {
    setCsrf(q.data?.csrf_token ?? null);
  }, [q.data]);

  const logout = useCallback(async () => {
    await apiLogout();
    setViewOverride(null);
    setEngOverride(undefined);
    q.reload(); // -> /api/session/me now 401 -> login screen
  }, [q]);

  const value = useMemo<SessionValue | null>(() => {
    if (!q.data) return null;
    const principal = q.data;
    const canBeOperator = principal.role === "operator";
    // A non-operator can never view as operator, whatever the override says.
    const viewRole: Role =
      viewOverride && (viewOverride === "client" || canBeOperator)
        ? viewOverride
        : principal.role;
    const engagementId =
      engOverride === undefined ? principal.engagement_id : engOverride;
    return {
      principal,
      viewRole,
      canBeOperator,
      setViewRole,
      engagementId,
      setEngagementId,
      logout,
    };
  }, [q.data, viewOverride, engOverride, setViewRole, setEngagementId, logout]);

  if (q.loading) {
    return <SplashState text="Establishing session…" />;
  }
  // Not authenticated -> show the login screen (re-fetch the session on success).
  if (q.error && q.error.status === 401) {
    return <Login onLoggedIn={q.reload} />;
  }
  if (q.error || !value) {
    return (
      <SplashState
        error
        text={q.error ? `${q.error.message} — ${q.error.hint}` : "No active session."}
      />
    );
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

function SplashState({ text, error }: { text: string; error?: boolean }) {
  return (
    <div className="rp-app">
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center" }}>
        <div className={"state" + (error ? " err" : "")} style={{ padding: 0 }}>
          <h4 className="disp">{error ? "Session error" : "Sentinel"}</h4>
          <p style={{ maxWidth: 360, fontSize: 13 }}>{text}</p>
        </div>
      </div>
    </div>
  );
}
