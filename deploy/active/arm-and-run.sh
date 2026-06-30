#!/usr/bin/env bash
# Neutral, autonomous engagement entrypoint for the active plane.
#
#   arm-and-run.sh <name> <includes-csv> [excludes-csv] [roe_level] [test_types-csv] [run_exploit]
#
# Source-agnostic: <includes> can be your own IPs/domains, a client letter's scope,
# or a bounty program's scope — same path. It:
#   1. find-or-creates the engagement (org + engagement) in the local control DB,
#   2. AUTO-arms the egress allowlist from the scope inclusions (CIDRs added directly;
#      domains resolved to their IPs) — the network backstop is DERIVED from scope,
#   3. runs the full gated pipeline (recon now, + nuclei exploitation if run_exploit=1
#      and the RoE permits) — every target still passes authorize_active_test().
#
# Example (your own server):
#   arm-and-run.sh "Acme Q3" "203.0.113.0/24,*.acme.com" "payments.acme.com" 3 "recon_active,web_owasp" 1
set -euo pipefail
NAME="${1:?usage: arm-and-run.sh <name> <includes-csv> [excludes] [roe_level] [types] [run_exploit]}"
INCLUDES="${2:?need includes-csv}"
EXCLUDES="${3:-}"
ROE="${4:-2}"
TYPES="${5:-recon_active,web_owasp}"
RUN_EXPLOIT="${6:-0}"
APP=/opt/recon-active
PSQL="sudo -u postgres psql -d recon -tAc"

case "$NAME$INCLUDES$EXCLUDES" in *"'"*) echo "no single quotes in args"; exit 2;; esac

echo "== provision engagement '$NAME' (find-or-create) =="
ORG=$($PSQL "WITH ins AS (INSERT INTO organizations(name) SELECT '$NAME' WHERE NOT EXISTS(SELECT 1 FROM organizations WHERE name='$NAME') RETURNING id) SELECT id FROM ins UNION ALL SELECT id FROM organizations WHERE name='$NAME' LIMIT 1")
ENG=$($PSQL "WITH ins AS (INSERT INTO engagements(organization_id,kind,status,name,active_window,roe_level,roe_text) SELECT '$ORG','client_pentest','active','$NAME',tstzrange(now()-interval '1 hour',now()+interval '365 days','[)'),$ROE,'neutral engagement' WHERE NOT EXISTS(SELECT 1 FROM engagements WHERE organization_id='$ORG') RETURNING id) SELECT id FROM ins UNION ALL SELECT id FROM engagements WHERE organization_id='$ORG' LIMIT 1")
echo "   org=$ORG eng=$ENG"

echo "== auto-arm egress from scope inclusions =="
"$APP/egress-allowlist.sh" enable >/dev/null 2>&1 || true
IFS=',' read -ra INCS <<< "$INCLUDES"
for inc in "${INCS[@]}"; do
  inc="$(echo "$inc" | xargs)"; [ -z "$inc" ] && continue
  if [[ "$inc" == *[a-zA-Z]* ]]; then          # a domain (maybe *.x) -> resolve to IPs
    dom="${inc#\*.}"
    for ip in $(getent ahostsv4 "$dom" 2>/dev/null | awk '{print $1}' | sort -u); do
      "$APP/egress-allowlist.sh" add "$ip" >/dev/null && echo "   + $ip (resolved $dom)"
    done
  else                                          # CIDR / bare IP
    "$APP/egress-allowlist.sh" add "$inc" >/dev/null && echo "   + $inc"
  fi
done

echo "== run autonomous gated pipeline =="
set -a; . "$APP/.active.env"; set +a
RECON_ORG_ID="$ORG" RECON_ENGAGEMENT_ID="$ENG" \
RECON_SCOPE_INCLUDES="$INCLUDES" RECON_SCOPE_EXCLUDES="$EXCLUDES" \
RECON_ROE_LEVEL="$ROE" RECON_TEST_TYPES="$TYPES" RECON_RUN_EXPLOIT="$RUN_EXPLOIT" \
  "$APP/.venv/bin/python" "$APP/scripts/run_engagement.py"
