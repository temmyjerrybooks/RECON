#!/usr/bin/env bash
# Idle guard for the active plane. When the box is NOT actively hunting, force it
# fail-closed INERT (egress armed + scope flushed -> no target reachable) and,
# if enabled, power it off after a sustained idle grace period. A systemd timer
# runs this every few minutes; it is a self-healing backstop to arm-and-run.
#
# "Actively hunting" = arm-and-run running, OR a recon tool running, OR an
# interactive login session present. Otherwise the box is idle.
#
# Config (env file /etc/default/recon-idle, all optional):
#   RECON_IDLE_POWEROFF_MIN   minutes of sustained idle before poweroff (0 = never; default 0)
#   RECON_IDLE_DISARM         1 = flush scope + arm egress when idle (default 1)
# Override: `touch /opt/recon-active/.maintenance` makes this a full no-op (for maintenance).
set -uo pipefail
APP=/opt/recon-active
STAMP=/run/recon-idle-since
[ -r /etc/default/recon-idle ] && . /etc/default/recon-idle
POWEROFF_MIN="${RECON_IDLE_POWEROFF_MIN:-0}"
DISARM="${RECON_IDLE_DISARM:-1}"

# maintenance override -> do nothing at all
if [ -e "$APP/.maintenance" ]; then
  logger -t recon-idle "maintenance flag present -> no-op"; exit 0
fi

# --- are we actively hunting right now? ---
busy=0
pgrep -f 'deploy/active/arm-and-run.sh'            >/dev/null 2>&1 && busy=1
pgrep -f 'run_engagement.py|active_recon_live.py'  >/dev/null 2>&1 && busy=1
# any recon tool by process NAME, independent of invocation path (/usr/bin vs /usr/local/bin vs bare)
pgrep '^(nmap|nuclei|httpx|naabu|dnsx|subfinder|masscan|ffuf|sqlmap)$' >/dev/null 2>&1 && busy=1
who 2>/dev/null | grep -q . && busy=1   # interactive (PTY) login present

if [ "$busy" = "1" ]; then
  rm -f "$STAMP"          # reset the idle clock
  exit 0
fi

# --- idle: make the box inert ---
if [ "$DISARM" = "1" ]; then
  "$APP/egress-allowlist.sh" enable >/dev/null 2>&1 || true   # OUTPUT default-DROP
  ipset flush recon_scope 2>/dev/null || true                # empty scope => no target reachable
fi

now=$(date +%s)
[ -f "$STAMP" ] || echo "$now" > "$STAMP"
since=$(cat "$STAMP" 2>/dev/null || echo "$now")
idle_min=$(( (now - since) / 60 ))
logger -t recon-idle "idle ${idle_min}m (disarm=$DISARM poweroff_at=${POWEROFF_MIN}m)"

# --- optional: power off after sustained idle ---
if [ "$POWEROFF_MIN" -gt 0 ] && [ "$idle_min" -ge "$POWEROFF_MIN" ]; then
  logger -t recon-idle "sustained idle ${idle_min}m >= ${POWEROFF_MIN}m -> powering off"
  /sbin/poweroff
fi
