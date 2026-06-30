# Recon stack deploy (Oracle box, co-located with the protected crypto bot)

The recon stack is the **disposable guest**; the `proscalp-ai-trader` bot is the
**protected incumbent**. Everything here is reversible with `docker compose -p
recon down` and leaves the bot untouched.

## Safety properties (verified at deploy)
- **Fences:** every service caps `cpus` + `mem_limit`; `cpu_shares < 1024` so the
  bot wins CPU contention. Stack ≈ 1.0 CPU / ≈3.0 GB.
- **Isolation:** own bridge `recon_net`, own Postgres + own volume
  `recon_postgres_data`. No mount touches `/opt/proscalp-ai-trader`.
- **Ports:** only the proxy publishes, only on `127.0.0.1:8443/8444` (SSH tunnel).
- **Disk:** logs capped (10m×3/service); backups go offsite, not local disk.
- **DB least-privilege:** API connects as `recon_api` (NOSUPERUSER/NOBYPASSRLS,
  member of `recon_app`); migrations/seed run as the `postgres` superuser.

## Deploy (run from this `deploy/` dir on the box, project = recon)
```bash
# 0. secrets
cp .env.example .env && edit .env   # random RECON_PG_SUPERPASS / RECON_API_PASS
# 1. TLS (self-signed, localhost smoke test)
mkdir -p certs && openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout certs/recon.key -out certs/recon.crt -subj "/CN=localhost"
# 2. portal static is shipped pre-built into ./portal_dist (built off-box to spare CPU)
# 3. build API image (light) + bring up data plane
docker compose -p recon build recon-api
docker compose -p recon up -d recon-postgres recon-redis recon-api recon-scheduler
# 4. migrations 001-008 (as postgres superuser)
for f in ../db/0*.sql; do cat "$f" | docker compose -p recon exec -T recon-postgres \
   psql -U postgres -d recon -v ON_ERROR_STOP=1 -f - ; done
# 5. least-priv role + grants
docker compose -p recon exec -T recon-postgres psql -U postgres -d recon \
   -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='recon_api') THEN CREATE ROLE recon_api LOGIN PASSWORD '$RECON_API_PASS' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS; END IF; END \$\$; GRANT recon_app TO recon_api;"
cat db/grants.sql | docker compose -p recon exec -T recon-postgres psql -U postgres -d recon -f -
# 6. dev seed (prints tokens) -> put into .env -> start proxy
docker compose -p recon run --rm -e RECON_ENVIRONMENT=dev \
   -e RECON_SEED_DATABASE_URL="postgresql://postgres:$RECON_PG_SUPERPASS@recon-postgres:5432/recon" \
   recon-api python scripts/seed_demo.py
# paste operator/client tokens into .env, then:
docker compose -p recon up -d recon-proxy
```

## Smoke test (from your workstation)
```bash
ssh -i <key> -L 8443:127.0.0.1:8443 -L 8444:127.0.0.1:8444 ubuntu@<box>
# operator portal: https://localhost:8443   client portal: https://localhost:8444
```

## Rollback (bot never touched)
```bash
docker compose -p recon down          # + add -v to also drop recon_postgres_data
~/recon-deploy/check-bot.sh           # confirm bot back at baseline
```
