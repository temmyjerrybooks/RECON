// The persistent chrome: rail (brand + nav + plane indicators), topbar (search,
// role toggle, account), and the always-present authorization-context bar.
// Reproduces the reference layout; data-driven where the mock was static.
import { useState, type ComponentType, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Crosshair,
  Eye,
  GitCompareArrows,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Network,
  Plus,
  Radar,
  ScrollText,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  User,
} from "lucide-react";

import { useSession } from "@/auth/SessionContext";
import { AuthBar } from "./AuthBar";

interface NavDef {
  to: string;
  label: string;
  icon: ComponentType<{ size?: number | string }>;
  operatorOnly?: boolean;
}

const NAV: NavDef[] = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/engagements", label: "Engagements", icon: Crosshair, operatorOnly: true },
  { to: "/assets", label: "Asset surface", icon: Network },
  { to: "/changes", label: "Changes", icon: GitCompareArrows },
  { to: "/triage", label: "Triage queue", icon: ListChecks, operatorOnly: true },
  { to: "/findings", label: "Findings", icon: ShieldAlert },
  { to: "/reports", label: "Reports", icon: ScrollText },
  { to: "/audit", label: "Audit log", icon: ScrollText, operatorOnly: true },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { viewRole, canBeOperator, setViewRole, engagementId, principal, logout } = useSession();
  const navigate = useNavigate();
  const [railOpen, setRailOpen] = useState(false);

  const isClient = viewRole === "client";
  const visibleNav = NAV.filter((n) => !(isClient && n.operatorOnly));

  const switchTo = (role: "operator" | "client") => {
    setViewRole(role);
    if (role === "client") navigate("/"); // operator-only routes disappear
    setRailOpen(false);
  };

  return (
    <div className="rp-app">
      <div className="rp-shell">
        <aside className={"rail" + (railOpen ? " open" : "")}>
          <div className="brand">
            <div className="brand-mark">
              <Radar size={18} />
            </div>
            <div>
              <div className="brand-name disp">Sentinel</div>
              <div className="brand-sub">Recon Platform</div>
            </div>
          </div>
          <nav className="nav" aria-label="Primary">
            <div className="nav-label">Operations</div>
            {visibleNav.map((n) => {
              const I = n.icon;
              return (
                <NavLink
                  key={n.to}
                  to={n.to}
                  end={n.to === "/"}
                  className={({ isActive }) => "nav-item" + (isActive ? " on" : "")}
                  onClick={() => setRailOpen(false)}
                >
                  <I size={16.5} /> {n.label}
                </NavLink>
              );
            })}
          </nav>
          <div className="plane">
            <div className="plane-row">
              <span className="pulse live" /> Passive plane <b>live</b>
            </div>
            <div className="plane-row">
              <span className={"pulse " + (engagementId ? "live" : "idle")} /> Active plane
              <b style={{ color: engagementId ? "var(--auth)" : "var(--tx-faint)" }}>
                {engagementId ? "engaged" : "idle"}
              </b>
            </div>
          </div>
        </aside>

        <div className="main">
          <header className="topbar">
            <button
              className="tbtn"
              aria-label="Toggle navigation"
              style={{ padding: 8 }}
              onClick={() => setRailOpen((v) => !v)}
            >
              <Menu size={16} />
            </button>
            <div className="search">
              <Search size={15} />
              <input placeholder="Search assets, findings, hosts…" aria-label="Search" />
              <kbd>⌘K</kbd>
            </div>
            <div className="spacer" />
            <div className="seg" role="group" aria-label="View as">
              <button
                className={!isClient ? "on" : ""}
                disabled={!canBeOperator}
                title={canBeOperator ? "Operator view" : "Your account is client-scoped"}
                onClick={() => switchTo("operator")}
              >
                <SlidersHorizontal size={13} /> Operator
              </button>
              <button className={isClient ? "on" : ""} onClick={() => switchTo("client")}>
                <Eye size={13} /> Client view
              </button>
            </div>
            {!isClient && (
              <button className="tbtn" onClick={() => navigate("/engagements")}>
                <Plus size={14} /> New engagement
              </button>
            )}
            <div className="avatar" aria-label="Account" title={principal.display_name}>
              <User size={16} />
            </div>
            <button className="tbtn" aria-label="Sign out" title="Sign out" onClick={() => logout()}>
              <LogOut size={14} /> Sign out
            </button>
          </header>

          <AuthBar />

          <div className="content">{children}</div>
        </div>
      </div>
    </div>
  );
}
