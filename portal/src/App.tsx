import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/AppShell";
import { SessionProvider, useSession } from "@/auth/SessionContext";
import { Loading } from "@/components/primitives";

// Code-split the views. recharts (Overview) and the larger tables/drawers stay out
// of the initial bundle, so the app shell paints fast and each view's chunk is
// fetched only when opened.
const Overview = lazy(() => import("@/routes/Overview").then((m) => ({ default: m.Overview })));
const Engagements = lazy(() => import("@/routes/Engagements").then((m) => ({ default: m.Engagements })));
const Assets = lazy(() => import("@/routes/Assets").then((m) => ({ default: m.Assets })));
const Changes = lazy(() => import("@/routes/Changes").then((m) => ({ default: m.Changes })));
const Triage = lazy(() => import("@/routes/Triage").then((m) => ({ default: m.Triage })));
const Findings = lazy(() => import("@/routes/Findings").then((m) => ({ default: m.Findings })));
const Reports = lazy(() => import("@/routes/Reports").then((m) => ({ default: m.Reports })));
const Audit = lazy(() => import("@/routes/Audit").then((m) => ({ default: m.Audit })));

/** Cosmetic client-side guard. The server is the real boundary (RLS + role). */
function RequireOperator({ children }: { children: ReactNode }) {
  const { viewRole } = useSession();
  if (viewRole !== "operator") return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <BrowserRouter>
      <SessionProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Overview />} />
            <Route
              path="engagements"
              element={
                <RequireOperator>
                  <Engagements />
                </RequireOperator>
              }
            />
            <Route path="assets" element={<Assets />} />
            <Route path="changes" element={<Changes />} />
            <Route
              path="triage"
              element={
                <RequireOperator>
                  <Triage />
                </RequireOperator>
              }
            />
            <Route path="findings" element={<Findings />} />
            <Route path="reports" element={<Reports />} />
            <Route
              path="audit"
              element={
                <RequireOperator>
                  <Audit />
                </RequireOperator>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </SessionProvider>
    </BrowserRouter>
  );
}

function Shell() {
  return (
    <AppShell>
      <Suspense fallback={<Loading label="Loading view…" />}>
        <Outlet />
      </Suspense>
    </AppShell>
  );
}
