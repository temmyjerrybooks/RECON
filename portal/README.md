# Sentinel portal

The production frontend, rebuilt from the approved `sentinel_console.jsx` design
reference as a React + Vite + TypeScript app that consumes the FastAPI backend.
Visual parity with the reference (tokens, type roles, the authorization-context
bar, all views) is the headline requirement — the design system is lifted
verbatim into [`src/styles/theme.css`](src/styles/theme.css); don't redesign it.

## Status (this slice)
- ✅ App shell (rail + nav + plane indicators + topbar + role toggle)
- ✅ The signature **authorization-context bar** (emerald-when-authorized,
  flips to the locked "Active capability locked" state with no engagement)
- ✅ **Overview** wired to live endpoints, with loading / empty / error states
- ⬜ The other seven views are navigable stubs, built next, view by view.

## Architecture
- `src/styles/theme.css` — the design system (verbatim tokens + components).
- `src/lib/` — typed `api` client + `useApi` hook (loading/error/abort), shared
  `types`, severity `palette`.
- `src/auth/SessionContext.tsx` — the authenticated principal + view role. **Not**
  a security boundary; the API enforces role + tenant on every request.
- `src/components/` — `AppShell`, `AuthBar`, shared `primitives`.
- `src/routes/` — one component per view (`Overview` is live).

## Run it (needs network for `npm install`)
```bash
cd portal
cp .env.example .env          # optionally set VITE_DEV_TOKEN to a seeded token
npm install
npm run dev                   # http://localhost:5173, proxies /api -> :8000
```
Backend (separate terminal, from repo root):
```bash
pip install -r requirements-dev.txt
# apply schema once:
psql "$RECON_DATABASE_URL" -f db/001_core_schema.sql
psql "$RECON_DATABASE_URL" -f db/002_portal_support.sql
RECON_SEED_DATABASE_URL="$RECON_DATABASE_URL" python scripts/seed_demo.py   # prints tokens
RECON_DATABASE_URL="$RECON_DATABASE_URL" uvicorn api.main:app --reload
```
Put the printed operator token in `portal/.env` as `VITE_DEV_TOKEN=…` to see live
data. In production the session is a same-origin httpOnly cookie instead.

## Build & deploy (Cloudflare Pages)
```bash
npm run build          # -> dist/  (static)
```
Deploy `dist/` to Cloudflare Pages; set `VITE_API_BASE` to the API origin at build
time. The API stays on the VM (passive plane); only static assets go to Pages.

## Accessibility
Responsive down to mobile (rail collapses), visible keyboard focus
(`:focus-visible`), and `prefers-reduced-motion` is honored (pulse/drawer/skeleton
animations disabled).
