// The signature element: the persistent authorization-context bar.
//
// It is present on EVERY screen. Emerald + ShieldCheck while an authorized
// engagement is in context; flips to the neutral, locked "Active capability
// locked" state when no engagement is selected. This is the product's identity —
// it makes the authorization binding (CLAUDE.md §1) visible at all times.
import { useNavigate } from "react-router-dom";
import { ChevronDown, Circle, GitCompareArrows, Lock, ShieldCheck } from "lucide-react";

import { useApi } from "@/lib/api";
import { useSession } from "@/auth/SessionContext";
import type { EngagementSummary } from "@/lib/types";

export function AuthBar() {
  const { engagementId, viewRole } = useSession();
  const navigate = useNavigate();
  const q = useApi<EngagementSummary>(
    engagementId ? `/api/engagements/${engagementId}` : null,
    [engagementId],
  );
  const eng = q.data;

  // Locked: no engagement selected, or its context couldn't be loaded.
  if (!engagementId || q.error || !eng) {
    return (
      <div className="authbar locked">
        <div className="auth-seal">
          <div className="auth-ring">
            <Lock size={19} />
          </div>
          <div>
            <div className="lbl">No engagement selected</div>
            <div className="nm disp">Active capability locked</div>
          </div>
        </div>
      </div>
    );
  }

  const pips = [0, 1, 2, 3];
  return (
    <div className="authbar">
      <div className="auth-seal">
        <div className="auth-ring">
          <ShieldCheck size={20} />
        </div>
        <div>
          <div className="lbl">Authorized engagement</div>
          <div className="nm disp">
            {eng.name}
            <span
              className="badge"
              style={{ color: "var(--auth)", background: "var(--auth-soft)" }}
            >
              <Circle size={7} fill="currentColor" /> {labelStatus(eng.status)}
            </span>
          </div>
        </div>
      </div>
      <div className="auth-meta">
        <div className="auth-cell">
          <div className="k">Scope</div>
          <div className="v">
            <span style={{ color: "var(--auth)" }}>{eng.includes} in</span> ·{" "}
            <span style={{ color: "var(--deny)" }}>{eng.excludes} excluded</span>
          </div>
        </div>
        <div className="auth-cell">
          <div className="k">Window</div>
          <div className="v">{eng.window}</div>
        </div>
        <div className="auth-cell">
          <div className="k">Rules of engagement</div>
          <div className="v">
            <span className="roe-pips">
              {pips.map((i) => (
                <i key={i} className={i < eng.roe_level ? "fill" : ""} />
              ))}
            </span>{" "}
            L{eng.roe_level}
          </div>
        </div>
        {viewRole === "operator" && (
          <div
            className="eng-switch"
            role="button"
            tabIndex={0}
            onClick={() => navigate("/engagements")}
            onKeyDown={(e) => e.key === "Enter" && navigate("/engagements")}
          >
            <GitCompareArrows size={14} /> Switch <ChevronDown size={13} />
          </div>
        )}
      </div>
    </div>
  );
}

function labelStatus(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}
