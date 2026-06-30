// Login screen — email + password. On success the server sets an HttpOnly session
// cookie and returns the CSRF token; we then reload the session and the app renders.
// There is no client-side privilege here: the logged-in principal + server checks
// decide everything.
import { useState, type FormEvent } from "react";
import { LogIn, Radar } from "lucide-react";

import { apiLogin, ApiError } from "@/lib/api";

export function Login({ onLoggedIn }: { onLoggedIn: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await apiLogin(email.trim(), password);
      onLoggedIn();
    } catch (e) {
      if (e instanceof ApiError && e.status === 429) {
        setErr("Too many attempts. Wait a moment and try again.");
      } else if (e instanceof ApiError && e.status === 401) {
        setErr("Invalid email or password.");
      } else {
        setErr("Couldn’t sign in. Check your connection and try again.");
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rp-app">
      <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 20 }}>
        <form className="panel" onSubmit={submit} style={{ width: 360, maxWidth: "94vw", padding: 26 }}>
          <div className="brand" style={{ marginBottom: 18 }}>
            <div className="brand-mark"><Radar size={18} /></div>
            <div>
              <div className="brand-name disp">Sentinel</div>
              <div className="brand-sub">Recon Platform</div>
            </div>
          </div>

          <div className="section-t">Email</div>
          <input
            className="ta"
            type="email"
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            required
            autoFocus
          />

          <div className="section-t">Password</div>
          <input
            className="ta"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            required
          />

          {err && (
            <p role="alert" style={{ color: "var(--crit, #fb5d76)", fontSize: 12.5, marginTop: 14 }}>
              {err}
            </p>
          )}

          <button className="btn pri" type="submit" disabled={busy} style={{ marginTop: 18, width: "100%", justifyContent: "center" }}>
            <LogIn size={15} /> {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
