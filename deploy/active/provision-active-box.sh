#!/usr/bin/env bash
# Provision an EPHEMERAL active-plane box (CLAUDE.md §8) from a fresh Ubuntu 22.04/24.04
# root shell. Idempotent: safe to re-run. Codifies the manual 2026-06-29 rebuild so each
# per-engagement Hetzner box is ready in ~5 min instead of 30.
#
# Workflow (per engagement):
#   1. hcloud server create ... (attach your reserved Primary IP)   # dedicated egress IP
#   2. rsync/tar the repo  ->  box:/opt/recon-active
#   3. ssh box: bash /opt/recon-active/deploy/active/provision-active-box.sh
#   4. arm-and-run.sh <name> <includes> [excludes] [roe] [types] [exploit]
#   5. tear the box down when the window closes (snapshot first if you want instant restore)
#
# OOB (interactsh) is NOT installed here — it must be persistent to catch delayed blind
# callbacks, so it lives on an always-on box, not this ephemeral one. See deploy/oob/.
set -euo pipefail
APP=/opt/recon-active
export DEBIAN_FRONTEND=noninteractive

echo "== [1/6] system packages =="
apt-get update -qq
apt-get install -y -qq nmap ipset unzip jq curl libpcap0.8 libpcap-dev \
  postgresql postgresql-contrib python3-venv python3-pip python3-dev >/dev/null

echo "== [2/6] ProjectDiscovery toolchain (latest releases -> /usr/local/bin) =="
cd /tmp
for repo in subfinder dnsx httpx naabu nuclei; do
  url=$(curl -s "https://api.github.com/repos/projectdiscovery/$repo/releases/latest" \
        | jq -r '.assets[].browser_download_url' | grep -iE "linux_amd64\.zip$" | head -1)
  [ -z "$url" ] && { echo "  !! $repo: no release URL"; continue; }
  curl -sL "$url" -o "$repo.zip"
  unzip -o -q "$repo.zip" "$repo" -d /usr/local/bin/ 2>/dev/null || unzip -o -q "$repo.zip" -d /usr/local/bin/
  chmod +x "/usr/local/bin/$repo"
  echo "  + $repo ($(basename "$url"))"
done
nuclei -update-templates >/dev/null 2>&1 || true
echo "  nuclei templates: $(find /root/nuclei-templates -name '*.yaml' 2>/dev/null | wc -l)"

echo "== [3/6] python venv + deps =="
cd "$APP"
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/pip install -q --upgrade pip >/dev/null
./.venv/bin/pip install -q -r requirements.txt
echo "  venv ready"

echo "== [4/6] control DB (recon) + migrations + roles =="
systemctl is-active --quiet postgresql || systemctl start postgresql
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='recon'" | grep -q 1 \
  || sudo -u postgres createdb recon
# apply migrations only on a fresh DB (assets table absent)
if ! sudo -u postgres psql -d recon -tAc \
     "SELECT 1 FROM information_schema.tables WHERE table_name='assets'" | grep -q 1; then
  for f in $(ls "$APP"/db/*.sql | sort -V); do
    sudo -u postgres psql -d recon -v ON_ERROR_STOP=1 -q -f "$f" >/dev/null
    echo "  migrated $(basename "$f")"
  done
else
  echo "  migrations already applied (assets table present) — skipping"
fi
# least-priv login role recon_active (member of recon_app, NOBYPASSRLS); rotate pw each run
PW=$(openssl rand -hex 20)
sudo -u postgres psql -d recon -v ON_ERROR_STOP=1 >/dev/null <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='recon_active') THEN
    CREATE ROLE recon_active LOGIN PASSWORD '${PW}' NOSUPERUSER NOINHERIT NOCREATEDB NOCREATEROLE NOBYPASSRLS IN ROLE recon_app;
  ELSE
    ALTER ROLE recon_active PASSWORD '${PW}';
  END IF;
END \$\$;
SQL
echo "${PW}" > /root/.recon_active_pw && chmod 600 /root/.recon_active_pw
echo "  recon_app + recon_active ready"

echo "== [5/6] .active.env (chmod 600; secret stays on box) =="
cat > "$APP/.active.env" <<ENV
RECON_DATABASE_URL=postgresql://recon_active:${PW}@localhost:5432/recon
RECON_DB_APP_ROLE=recon_app
RECON_DB_POOL_MIN=1
RECON_DB_POOL_MAX=10
RECON_ENVIRONMENT=prod
ENV
chmod 600 "$APP/.active.env"

echo "== [6/7] egress backstop (installed UNARMED; arm-and-run arms it per engagement) =="
install -m 0755 "$APP/deploy/active/egress-allowlist.sh" "$APP/egress-allowlist.sh"
"$APP/egress-allowlist.sh" status >/dev/null && echo "  egress-allowlist.sh installed (OUTPUT ACCEPT)"

echo "== [7/7] idle guard (inert when not hunting; poweroff OFF by default) =="
install -m 0755 "$APP/deploy/active/idle-guard.sh" "$APP/idle-guard.sh"
install -m 0755 "$APP/deploy/active/active-agent-runner.sh" "$APP/active-agent-runner.sh"
install -m 0644 "$APP/deploy/active/systemd/recon-idle.service" /etc/systemd/system/recon-idle.service
install -m 0644 "$APP/deploy/active/systemd/recon-idle.timer"   /etc/systemd/system/recon-idle.timer
install -m 0644 "$APP/deploy/active/systemd/recon-active-agent.service" /etc/systemd/system/recon-active-agent.service
# poweroff only saves money on uptime-billed hosts (e.g. TIREHIVE); on destroy-billed hosts
# (Hetzner) leave it 0 and just destroy the box. Disarm-when-idle is a universal safety win.
[ -f /etc/default/recon-idle ] || printf 'RECON_IDLE_POWEROFF_MIN=0\nRECON_IDLE_DISARM=1\n' > /etc/default/recon-idle
systemctl daemon-reload
systemctl enable --now recon-idle.timer >/dev/null 2>&1 && echo "  recon-idle.timer enabled"
echo "  recon-active-agent.service installed but not enabled (portal job bridge is opt-in)"

echo ""
echo "ACTIVE BOX READY. Next: $APP/deploy/active/arm-and-run.sh <name> <includes-csv> ..."
echo "Gate self-test: provision a loopback engagement and run scripts/active_recon_live.py"
