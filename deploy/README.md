# deploy — production kit for the Risk Radar API

Purpose: run the FastAPI backend on the shared EC2 host `apps-1` (with gamecut and misescene) and ship every
`main` commit there from GitHub Actions. The web app is a static build on AWS Amplify (`amplify.yml` at the repo root).

Last updated: v0.3.34

## What runs where

| Piece | Where | Notes |
| --- | --- | --- |
| Web app | AWS Amplify, `https://riskradar.ryan-yan.site` | Built from `frontend/` by `amplify.yml`; `VITE_API_BASE_URL` = `https://api.riskradar.ryan-yan.site` |
| nginx vhost | `/etc/nginx/conf.d/riskradar.conf` | `api.riskradar.ryan-yan.site`; TLS from `/etc/nginx/ssl/api.riskradar.ryan-yan.site.{pem,key}` (acme.sh, HTTP-01, webroot `/var/www/acme`); HSTS; 64 KB bodies; 120 s read timeout; 10 r/s per IP (burst 40) |
| API | `riskradar.service`, uvicorn 1 worker on `127.0.0.1:8090` | User `riskradar`; code `/opt/riskradar/current` → `releases/<sha>`; `MemoryMax=1024M`; `--proxy-headers --forwarded-allow-ips 127.0.0.1` |
| MySQL | native, `127.0.0.1:3306`, db/user `risk_radar` | Shared with gamecut; `/etc/mysql/conf.d/riskradar.cnf` sets `innodb_ft_min_token_size=2` (so "AI" is searchable) |
| Qdrant | docker `riskradar-qdrant`, `127.0.0.1:6333/6334` | `qdrant/qdrant:v1.20.3`, `mem_limit 512m` |
| Neo4j | docker `riskradar-neo4j`, bolt `127.0.0.1:7687` | `neo4j:2026.10.2-community`, heap 512m, page cache 128m, `mem_limit 1024m` |
| Config + secrets | `/etc/riskradar/riskradar.env` (0640 root:riskradar) | Generated once by bootstrap; read by systemd, `riskradar-release` and docker compose |
| State | `/var/lib/riskradar/artifacts/models` (classifier `<version>.joblib`), `/var/lib/riskradar/data/models/fastembed` (embedding model) | The API reads both from disk; everything else lives in MySQL/Qdrant/Neo4j |
| Logs | `journalctl -u riskradar`, `/var/log/riskradar/*.log`, `/var/log/nginx/riskradar.*.log` | |

Public-traffic protection: per client IP at most 10 risk checks and 30 chat messages per hour use the LLM, and
the whole site at most 500 LLM calls per UTC day (`RR_AI_LIMIT_*`). Over a limit the request still succeeds with
the offline template answer and `"notice": "ai_limit"`; the web app then says "AI is busy right now". The
counters are in process memory, which is correct only because the API runs one uvicorn worker; they reset on
restart.

## Files

- `bootstrap-riskradar.sh` — idempotent root setup: users `riskradar` (service) and `riskradar-deploy` (key-only,
  forced command `riskradar-deploy-gate`, sudo NOPASSWD only for `/usr/local/sbin/riskradar-release`), dirs, env
  file, MySQL db/user, Qdrant + Neo4j compose project, systemd unit, nginx vhost, acme.sh cert (`--no-certs` skips).
- `riskradar-release <sha>` — unpack `~riskradar-deploy/incoming/<sha>.tar`, build the venv (pip cache
  `/var/cache/riskradar/pip`), `risk-radar init-db`, flip `current`, restart, poll `/api/v1/ready` for 90 s, warm
  `/api/v1/analytics/incident-map`, roll back to the previous release on failure, keep 3 releases.
- `riskradar-deploy-gate` — the only commands the CI key may run: `scp -t incoming/<sha>.tar` and
  `sudo -n /usr/local/sbin/riskradar-release <sha>`.
- `export-data.sh` (dev box) / `import-data.sh` (host) — move MySQL dump, Qdrant snapshots, Neo4j dump, model
  artifacts and the embedding cache. Exports land in `artifacts/deploy-export/` (git-ignored).
- `docker-compose.yml`, `riskradar.service`, `nginx/riskradar.conf`, `nginx/riskradar-http.conf` — installed by
  bootstrap (the HTTP-only vhost is used until a certificate exists).

## First install

Prerequisites: DNS `api.riskradar.ryan-yan.site` A → `3.23.204.127` (Cloudflare, DNS only); an ed25519 key pair
for CI (`ssh-keygen -t ed25519 -f riskradar_ci -N ''`).

1. Dev box: `docker compose up -d`, then `bash deploy/export-data.sh` →
   `artifacts/deploy-export/riskradar-data-<stamp>.tar`.
2. Copy kit and data: `scp -r deploy riskradar_ci.pub artifacts/deploy-export/riskradar-data-<stamp>.tar ubuntu@3.23.204.127:~/`
3. Host: `cd ~/deploy && sudo bash ./bootstrap-riskradar.sh --deploy-pubkey ~/riskradar_ci.pub [--amplify-app-id <id>]`
   (type the OpenAI key at the prompt, or pipe it: `printf '%s\n' "$KEY" | sudo bash ./bootstrap-riskradar.sh ...`).
4. Host: `sudo bash ./import-data.sh ~/riskradar-data-<stamp>.tar`
5. GitHub → Settings → Environments → `production`: secrets `DEPLOY_HOST` (`3.23.204.127`), `DEPLOY_SSH_KEY`
   (private key), `DEPLOY_KNOWN_HOSTS` (`ssh-keyscan -t ed25519 3.23.204.127`, verified against the host).
6. Run the `deploy-backend` workflow (Actions → Run workflow) or push to `main`.
7. Check: `curl https://api.riskradar.ryan-yan.site/api/v1/ready`.

Amplify: connect the repo (branch `main`), monorepo app root `frontend`, env `VITE_API_BASE_URL`, the SPA rewrite
from the `amplify.yml` header, custom domain `riskradar.ryan-yan.site`. Then re-run bootstrap with
`--amplify-app-id <id>` (or edit `RR_API_CORS_ORIGIN_REGEX`) and `sudo systemctl restart riskradar`.

## CI/CD

`.github/workflows/deploy-backend.yml` runs on pushes to `main` touching `src/`, `tests/`, `deploy/`,
`pyproject.toml` or the workflow, and on manual dispatch: `test` (Python 3.12, ruff, unit tests) then `deploy`
(environment `production`, one at a time): `git archive` of the commit → `scp -O` → `sudo -n riskradar-release <sha>`.
Host keys are pinned (`StrictHostKeyChecking yes`). There is no `pull_request` trigger, so PRs never see secrets.

## Rollback and operations

- Retrain after a release that changes `ml/candidates.py` or the training code (a release does not run the
  pipeline): on the host,
  `sudo runuser -u riskradar -- bash -c 'set -a; . /etc/riskradar/riskradar.env; set +a; cd /opt/riskradar/current && exec .venv/bin/risk-radar ingest --stages train_model,predict_risks'`,
  then `sudo systemctl restart riskradar` so the API loads the new active model, and compare
  `GET /api/v1/models/active` with the numbers in the docs.
- Amplify builds on a GitHub push webhook and matches it by repository name. After renaming the repo, open the app in
  the Amplify console, App settings, Branch settings, Reconnect Repository; then redeliver the last push from the
  repo's webhook page (or push a commit) to start a build. Without this, pushes are accepted (HTTP 202) and ignored.
- Automatic: a release that is not ready within 90 s is replaced by the previous one.
- Manual: `ls -t /opt/riskradar/releases`, then `sudo riskradar-release <older sha>` (a kept release is reused without
  a tarball), or point the link by hand:
  `sudo ln -sfn /opt/riskradar/releases/<sha> /opt/riskradar/current && sudo systemctl restart riskradar`.
- Logs: `journalctl -u riskradar -f`; app files in `/var/log/riskradar/`; nginx in `/var/log/nginx/riskradar.*`.
- Stores: `sudo docker compose --env-file /etc/riskradar/riskradar.env -f /opt/riskradar/services/docker-compose.yml ps`.
- Config change: edit `/etc/riskradar/riskradar.env`, then `sudo systemctl restart riskradar`.
- Certificates renew through the existing acme.sh cron (installed cert reloads nginx).
