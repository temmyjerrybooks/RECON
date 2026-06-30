// Typed fetch client + a tiny data-fetching hook (no react-query dependency —
// keep the bundle lean). All reads go through here so auth, base URL, and error
// shaping are consistent and the safety story stays server-side.
import { useCallback, useEffect, useRef, useState } from "react";

import type { SessionInfo } from "./types";

const BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");
// Dev-ONLY convenience: a bearer token for a seeded principal, sent ONLY when
// running the Vite dev server (import.meta.env.DEV). Production builds never send
// it — auth is the HttpOnly session cookie (credentials: "include" carries it).
const DEV_TOKEN = import.meta.env.VITE_DEV_TOKEN as string | undefined;

// The live session's CSRF token (synchronizer pattern). Set after login / from
// /api/session/me; sent as X-CSRF-Token on every state-changing (non-GET) request.
let csrfToken: string | null = null;
export function setCsrf(token: string | null): void {
  csrfToken = token;
}

export class ApiError extends Error {
  status: number;
  /** A short, user-facing hint on how to resolve the failure. */
  hint: string;
  constructor(status: number, message: string, hint = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.hint = hint;
  }
}

function hintFor(status: number): string {
  switch (status) {
    case 401:
      return "Your session is not authenticated. Sign in again.";
    case 403:
      return "Your role is not authorized for this data. Switch to an account that is.";
    case 404:
      return "The requested resource does not exist or is outside your scope.";
    case 0:
      return "Could not reach the API. Check that the backend is running and VITE_API_BASE is correct.";
    default:
      return status >= 500
        ? "The server failed to handle the request. Check the API logs."
        : "Unexpected response from the API.";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  // Dev-only bearer token (never in a production build).
  if (import.meta.env.DEV && DEV_TOKEN) headers.set("Authorization", `Bearer ${DEV_TOKEN}`);
  // CSRF token on state-changing requests.
  const method = (init.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD" && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(0, "Network request failed", hintFor(0));
  }

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body?.detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, String(detail), hintFor(res.status));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const apiGet = <T>(path: string, signal?: AbortSignal) =>
  request<T>(path, { method: "GET", signal });

export const apiPost = <T>(path: string, body: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

/** Log in with email + password. On success the server sets the session cookie;
 * we capture the CSRF token for subsequent state-changing requests. */
export async function apiLogin(email: string, password: string): Promise<SessionInfo> {
  const info = await apiPost<SessionInfo>("/api/auth/login", { email, password });
  setCsrf(info.csrf_token ?? null);
  return info;
}

/** Log out: revoke the server session + clear the cookie, and drop the CSRF token. */
export async function apiLogout(): Promise<void> {
  try {
    await apiPost<void>("/api/auth/logout", {});
  } finally {
    setCsrf(null);
  }
}

export interface QueryState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

/**
 * Minimal GET hook with loading/error and a strict latest-wins guard. `deps`
 * re-fetches when changed; skips entirely when `path` is null.
 *
 * RACE SAFETY: each run claims a monotonically increasing request id. A response
 * (resolve OR reject) is applied ONLY if its id is still the latest. Switching
 * the engagement context (path/deps change) bumps the id, so a slow earlier
 * response — e.g. tenant A's — can never paint into tenant B's view, even if it
 * resolved after the switch. Abort is kept as an efficiency layer on top.
 */
export function useApi<T>(path: string | null, deps: unknown[] = []): QueryState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState<boolean>(path !== null);
  const [nonce, setNonce] = useState(0);
  const reqIdRef = useRef(0);

  const reload = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    const reqId = ++reqIdRef.current;
    const isCurrent = () => reqId === reqIdRef.current;

    if (path === null) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    apiGet<T>(path, ctrl.signal)
      .then((d) => {
        if (!isCurrent()) return; // superseded — ignore stale data
        setData(d);
        setError(null);
        setLoading(false);
      })
      .catch((e) => {
        if (!isCurrent() || ctrl.signal.aborted) return;
        setError(e instanceof ApiError ? e : new ApiError(0, String(e)));
        setLoading(false);
      });
    return () => {
      // Invalidate this request so any late resolve/reject is ignored, and abort
      // the in-flight fetch. The next run claims a fresh id.
      reqIdRef.current++;
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, nonce, ...deps]);

  return { data, error, loading, reload };
}
