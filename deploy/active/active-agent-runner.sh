#!/usr/bin/env bash
# Optional durable launcher for the Oracle portal job-bridge agent.
#
# This does not replace arm-and-run.sh. It is for the workflow where Oracle owns
# engagement_jobs and Tirehive polls/runs them. The launcher loads the existing
# active-plane env file, then falls back to .cc_org/.cc_eng for the current org
# and engagement ids used during operator-led runs.
set -euo pipefail

APP="${RECON_ACTIVE_HOME:-/opt/recon-active}"
PY="${RECON_PYTHON:-$APP/.venv/bin/python}"

if [ -f "$APP/.active.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$APP/.active.env"
  set +a
fi

if [ -z "${RECON_ORG_ID:-}" ] && [ -f "$APP/.cc_org" ]; then
  RECON_ORG_ID="$(tr -d '\r\n' < "$APP/.cc_org")"
  export RECON_ORG_ID
fi

if [ -z "${RECON_ENGAGEMENT_ID:-}" ] && [ -f "$APP/.cc_eng" ]; then
  RECON_ENGAGEMENT_ID="$(tr -d '\r\n' < "$APP/.cc_eng")"
  export RECON_ENGAGEMENT_ID
fi

: "${RECON_DATABASE_URL:?RECON_DATABASE_URL is required in $APP/.active.env}"
: "${RECON_ORG_ID:?RECON_ORG_ID is required or $APP/.cc_org must exist}"
: "${RECON_ENGAGEMENT_ID:?RECON_ENGAGEMENT_ID is required or $APP/.cc_eng must exist}"

export PYTHONUNBUFFERED=1
cd "$APP"
exec "$PY" "$APP/scripts/active_agent.py" "$@"
