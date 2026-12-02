#!/usr/bin/env bash
# One-time (idempotent) host setup for AI Risk Radar on the shared apps-1 host. Run as root from a
# copy of the repo's deploy/ directory:
#
#   sudo bash ./bootstrap-riskradar.sh --deploy-pubkey ci_deploy.pub [--amplify-app-id d123abc] [--no-certs]
#
# On the first run (no /etc/riskradar/riskradar.env yet) the OpenAI API key is read from stdin
# (prompted without echo on a terminal; empty = offline mode). Later runs keep the env file.
set -euo pipefail

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly KIT_DIR
readonly API_HOST=api.riskradar.ryan-yan.site
readonly WEB_ORIGIN=https://riskradar.ryan-yan.site
readonly APP_USER=riskradar
readonly DEPLOY_USER=riskradar-deploy
readonly ENV_DIR=/etc/riskradar
readonly ENV_FILE="$ENV_DIR/riskradar.env"
readonly APP_ROOT=/opt/riskradar
readonly STATE_DIR=/var/lib/riskradar
readonly LOG_DIR=/var/log/riskradar
readonly COMPOSE_FILE="$APP_ROOT/services/docker-compose.yml"
readonly NGINX_CONF=/etc/nginx/conf.d/riskradar.conf
readonly SSL_DIR=/etc/nginx/ssl
readonly ACME=/root/.acme.sh/acme.sh
readonly ACME_WEBROOT=/var/www/acme
readonly MYSQL_CNF=/etc/mysql/conf.d/riskradar.cnf
readonly AMPLIFY_PLACEHOLDER=REPLACE_WITH_AMPLIFY_APP_ID

log() { printf '[bootstrap-riskradar] %s\n' "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

usage() {
  sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  exit "${1:-0}"
}

with_certs=1
deploy_pubkey=""
amplify_app_id=""
while (($#)); do
  case "$1" in
    --no-certs) with_certs=0 ;;
    --deploy-pubkey) deploy_pubkey="${2:?--deploy-pubkey needs a file}"; shift ;;
    --amplify-app-id) amplify_app_id="${2:?--amplify-app-id needs a value}"; shift ;;
    -h | --help) usage 0 ;;
    *) log "unknown argument: $1"; usage 2 ;;
  esac
  shift
done

[[ $EUID -eq 0 ]] || die "run as root"
[[ -z "$amplify_app_id" || "$amplify_app_id" =~ ^[a-z0-9]+$ ]] || die "invalid Amplify app id"
[[ -z "$deploy_pubkey" || -f "$deploy_pubkey" ]] || die "no such file: $deploy_pubkey"
for f in docker-compose.yml riskradar.service riskradar-release riskradar-deploy-gate \
  nginx/riskradar.conf nginx/riskradar-http.conf; do
  [[ -f "$KIT_DIR/$f" ]] || die "kit file missing: $KIT_DIR/$f"
done
command -v docker >/dev/null || die "docker is not installed"
command -v mysql >/dev/null || die "mysql client is not installed"
command -v nginx >/dev/null || die "nginx is not installed"

# Print a random hex secret of $1 bytes.
secret() { openssl rand -hex "$1"; }

# Install a file only when its content differs; return 0 when it changed.
install_if_changed() {
  local src="$1" dst="$2" mode="$3"
  if [[ -f "$dst" ]] && cmp -s "$src" "$dst"; then
    return 1
  fi
  install -m "$mode" -o root -g root "$src" "$dst"
  return 0
}

# Run SQL from stdin as the MySQL admin (root over the unix socket unless MYSQL_ADMIN_ARGS says otherwise).
mysql_admin() {
  # shellcheck disable=SC2086 # MYSQL_ADMIN_ARGS is an intentional word list.
  mysql ${MYSQL_ADMIN_ARGS:-} --protocol=socket -uroot
}

log "packages"
export DEBIAN_FRONTEND=noninteractive
missing=()
for pkg in python3-venv python3-pip curl openssl; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if ((${#missing[@]})); then
  apt-get update -qq
  apt-get install -y -qq "${missing[@]}"
fi

log "users"
if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$STATE_DIR" --no-create-home --shell /usr/sbin/nologin "$APP_USER"
fi
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash "$DEPLOY_USER"
fi
# Key-only: '*' is not a valid hash, so password login is impossible while public keys still work.
usermod -p '*' "$DEPLOY_USER"
deploy_home="$(getent passwd "$DEPLOY_USER" | cut -d: -f6)"
install -d -m 0750 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$deploy_home/incoming"
install -d -m 0700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$deploy_home/.ssh"
if [[ -n "$deploy_pubkey" ]]; then
  key="$(grep -E '^(ssh-ed25519|ecdsa-sha2-nistp256|ssh-rsa) ' "$deploy_pubkey" | head -n1)"
  [[ -n "$key" ]] || die "$deploy_pubkey holds no public key"
  printf 'restrict,command="/usr/local/sbin/riskradar-deploy-gate" %s\n' "$key" \
    >"$deploy_home/.ssh/authorized_keys"
  chown "$DEPLOY_USER:$DEPLOY_USER" "$deploy_home/.ssh/authorized_keys"
  chmod 0600 "$deploy_home/.ssh/authorized_keys"
elif [[ ! -s "$deploy_home/.ssh/authorized_keys" ]]; then
  log "warning: no deploy key installed yet (re-run with --deploy-pubkey <file>)"
fi

log "directories"
install -d -m 0755 -o root -g root "$APP_ROOT" "$APP_ROOT/releases" "$APP_ROOT/services"
install -d -m 0750 -o "$APP_USER" -g "$APP_USER" "$STATE_DIR" "$STATE_DIR/artifacts" \
  "$STATE_DIR/artifacts/models" "$STATE_DIR/data" "$STATE_DIR/data/models" \
  "$STATE_DIR/data/models/fastembed" "$LOG_DIR"
install -d -m 0700 -o root -g root /var/cache/riskradar /var/cache/riskradar/pip
install -d -m 0750 -o root -g "$APP_USER" "$ENV_DIR"

log "scripts and sudo rule"
install -m 0755 -o root -g root "$KIT_DIR/riskradar-release" /usr/local/sbin/riskradar-release
install -m 0755 -o root -g root "$KIT_DIR/riskradar-deploy-gate" /usr/local/sbin/riskradar-deploy-gate
sudoers_tmp="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: /usr/local/sbin/riskradar-release\n' "$DEPLOY_USER" >"$sudoers_tmp"
visudo -cf "$sudoers_tmp" >/dev/null
install -m 0440 -o root -g root "$sudoers_tmp" /etc/sudoers.d/riskradar-deploy
rm -f "$sudoers_tmp"

log "environment file"
if [[ ! -f "$ENV_FILE" ]]; then
  if [[ -t 0 ]]; then
    read -r -s -p "OpenAI API key (empty = offline mode): " openai_key
    echo
  else
    IFS= read -r openai_key || true
  fi
  openai_key="${openai_key//[$'\r\n ']/}"
  [[ -z "$openai_key" || "$openai_key" =~ ^[A-Za-z0-9_-]+$ ]] || die "unexpected OpenAI key format"
  app_id="${amplify_app_id:-$AMPLIFY_PLACEHOLDER}"
  umask 027
  cat >"$ENV_FILE" <<EOF
# AI Risk Radar production environment (generated by bootstrap-riskradar.sh). Never commit or print.
RR_ENV=prod
RR_LOG_LEVEL=INFO
RR_LOG_FILE_LEVEL=INFO
RR_PATH_DATA_DIR=$STATE_DIR/data
RR_PATH_ARTIFACTS_DIR=$STATE_DIR/artifacts
RR_PATH_LOGS_DIR=$LOG_DIR
RR_EMBEDDING_CACHE_DIR=$STATE_DIR/data/models/fastembed

RR_MYSQL_HOST=127.0.0.1
RR_MYSQL_PORT=3306
RR_MYSQL_DATABASE=risk_radar
RR_MYSQL_USER=risk_radar
RR_MYSQL_PASSWORD=$(secret 24)
RR_MYSQL_POOL_SIZE=5
RR_MYSQL_MAX_OVERFLOW=10

RR_QDRANT_URL=http://127.0.0.1:6333
RR_NEO4J_URI=bolt://127.0.0.1:7687
RR_NEO4J_USER=neo4j
RR_NEO4J_PASSWORD=$(secret 24)

OPENAI_API_KEY=$openai_key
RR_OPENAI_MAX_CONCURRENCY=2

# Public HTTP surface. JSON lists must stay single-quoted (read by systemd, bash and pydantic).
RR_API_CORS_ORIGINS='["$WEB_ORIGIN"]'
# Amplify default domains (<branch>.<app id>.amplifyapp.com); set the app id once Amplify exists.
RR_API_CORS_ORIGIN_REGEX='^https://[a-z0-9-]+[.]${app_id}[.]amplifyapp[.]com\$'
RR_API_ALLOWED_HOSTS='["$API_HOST","127.0.0.1","localhost"]'

# Public-traffic AI limits (in-process; one uvicorn worker).
RR_AI_LIMIT_ASSESSMENTS_PER_HOUR=10
RR_AI_LIMIT_CHAT_MESSAGES_PER_HOUR=30
RR_AI_LIMIT_LLM_CALLS_PER_DAY=500
EOF
  umask 022
  log "wrote $ENV_FILE (secrets generated)"
else
  log "$ENV_FILE exists; kept"
  if [[ -n "$amplify_app_id" ]] && grep -q "$AMPLIFY_PLACEHOLDER" "$ENV_FILE"; then
    sed -i "s/$AMPLIFY_PLACEHOLDER/$amplify_app_id/" "$ENV_FILE"
    log "set Amplify app id in CORS regex"
  fi
fi
chown root:"$APP_USER" "$ENV_FILE"
chmod 0640 "$ENV_FILE"
grep -q "$AMPLIFY_PLACEHOLDER" "$ENV_FILE" &&
  log "note: Amplify app id still a placeholder in $ENV_FILE (re-run with --amplify-app-id)"

# Read one KEY=value from the env file without sourcing it into this shell.
env_value() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -n1; }

log "mysql database and user"
mysql_password="$(env_value RR_MYSQL_PASSWORD)"
[[ "$mysql_password" =~ ^[0-9a-f]+$ ]] || die "RR_MYSQL_PASSWORD in $ENV_FILE must be hex"
mysql_admin <<SQL
CREATE DATABASE IF NOT EXISTS risk_radar CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER IF NOT EXISTS 'risk_radar'@'localhost' IDENTIFIED BY '$mysql_password';
CREATE USER IF NOT EXISTS 'risk_radar'@'127.0.0.1' IDENTIFIED BY '$mysql_password';
ALTER USER 'risk_radar'@'localhost' IDENTIFIED BY '$mysql_password';
ALTER USER 'risk_radar'@'127.0.0.1' IDENTIFIED BY '$mysql_password';
GRANT ALL PRIVILEGES ON risk_radar.* TO 'risk_radar'@'localhost';
GRANT ALL PRIVILEGES ON risk_radar.* TO 'risk_radar'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL
# Full-text search must index 2-letter tokens ("AI"); server-wide, so it needs a MySQL restart.
mysql_cnf_tmp="$(mktemp)"
printf '# AI Risk Radar: index 2-letter words (e.g. "AI") in FULLTEXT indexes.\n[mysqld]\ninnodb_ft_min_token_size=2\n' >"$mysql_cnf_tmp"
if install_if_changed "$mysql_cnf_tmp" "$MYSQL_CNF" 0644; then
  log "restarting mysql for innodb_ft_min_token_size=2 (brief blip for all apps)"
  systemctl restart mysql
fi
rm -f "$mysql_cnf_tmp"

log "qdrant + neo4j (docker compose)"
install -m 0644 -o root -g root "$KIT_DIR/docker-compose.yml" "$COMPOSE_FILE"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d --wait

log "systemd unit"
if install_if_changed "$KIT_DIR/riskradar.service" /etc/systemd/system/riskradar.service 0644; then
  systemctl daemon-reload
fi
systemctl enable riskradar.service >/dev/null
if [[ -L "$APP_ROOT/current" ]]; then
  systemctl restart riskradar.service
else
  log "no release yet: the first CI deploy (or riskradar-release <sha>) starts the API"
fi

log "nginx"
install -d -m 0755 "$ACME_WEBROOT"
cert="$SSL_DIR/$API_HOST.pem"
key="$SSL_DIR/$API_HOST.key"
if [[ -f "$cert" && -f "$key" ]]; then
  install -m 0644 -o root -g root "$KIT_DIR/nginx/riskradar.conf" "$NGINX_CONF"
else
  install -m 0644 -o root -g root "$KIT_DIR/nginx/riskradar-http.conf" "$NGINX_CONF"
fi
nginx -t
systemctl reload nginx

if ((with_certs)); then
  [[ -x "$ACME" ]] || die "acme.sh not found at $ACME"
  log "certificate for $API_HOST (HTTP-01 webroot)"
  rc=0
  "$ACME" --issue -d "$API_HOST" -w "$ACME_WEBROOT" --server letsencrypt || rc=$?
  # acme.sh exits 2 when the certificate exists and is not due for renewal.
  ((rc == 0 || rc == 2)) || die "acme.sh --issue failed ($rc); is DNS for $API_HOST pointing here?"
  install -d -m 0755 "$SSL_DIR"
  "$ACME" --install-cert -d "$API_HOST" \
    --key-file "$key" \
    --fullchain-file "$cert" \
    --reloadcmd "systemctl reload nginx"
  chmod 0600 "$key"
  install -m 0644 -o root -g root "$KIT_DIR/nginx/riskradar.conf" "$NGINX_CONF"
  nginx -t
  systemctl reload nginx
else
  log "--no-certs: skipped acme.sh; vhost stays HTTP-only until certificates exist"
fi

log "done"
log "next: import data (import-data.sh), then deploy a release (CI or riskradar-release <sha>)"
