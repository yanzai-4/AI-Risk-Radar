#!/usr/bin/env bash
# Restore the data exported by export-data.sh on the host (run as root after bootstrap-riskradar.sh):
#
#   sudo bash ./import-data.sh /tmp/riskradar-data-<stamp>.tar
#
# Replaces the risk_radar MySQL database contents, the Qdrant collections, the Neo4j graph, the model
# artifacts (/var/lib/riskradar/artifacts/models) and the embedding cache
# (/var/lib/riskradar/data/models/fastembed). The API is stopped meanwhile and restarted afterwards
# when a release is installed.
set -euo pipefail

readonly ENV_FILE=/etc/riskradar/riskradar.env
readonly COMPOSE_FILE=/opt/riskradar/services/docker-compose.yml
readonly STATE_DIR=/var/lib/riskradar
readonly QDRANT=http://127.0.0.1:6333
readonly SERVICE=riskradar.service

log() { printf '[import-data] %s\n' "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "run as root"
[[ $# -eq 1 && -f "$1" ]] || die "usage: import-data.sh <riskradar-data-*.tar>"
[[ -f "$ENV_FILE" && -f "$COMPOSE_FILE" ]] || die "run bootstrap-riskradar.sh first"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
tar -xf "$1" -C "$work"
src="$(find "$work" -mindepth 1 -maxdepth 1 -type d | head -n1)"
for f in mysql/risk_radar.sql.gz neo4j/neo4j.dump; do
  [[ -s "$src/$f" ]] || die "archive lacks $f"
done

compose() { docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"; }
# shellcheck disable=SC2086 # MYSQL_ADMIN_ARGS is an intentional word list.
mysql_admin() { mysql ${MYSQL_ADMIN_ARGS:-} --protocol=socket -uroot "$@"; }

log "stopping the API"
systemctl stop "$SERVICE" 2>/dev/null || true

log "mysql: restoring risk_radar"
gzip -cd "$src/mysql/risk_radar.sql.gz" | mysql_admin --default-character-set=utf8mb4

log "qdrant: restoring collections"
shopt -s nullglob
snapshots=("$src"/qdrant/*.snapshot)
((${#snapshots[@]})) || die "archive has no qdrant snapshots"
for snap in "${snapshots[@]}"; do
  name="$(basename "$snap" .snapshot)"
  [[ "$name" =~ ^[A-Za-z0-9_.-]+$ ]] || die "bad collection name: $name"
  curl -fsS --max-time 600 -X POST \
    "$QDRANT/collections/$name/snapshots/upload?priority=snapshot&wait=true" \
    -H 'Content-Type: multipart/form-data' -F "snapshot=@$snap" >/dev/null
  log "  $name"
done

log "neo4j: loading graph dump"
compose stop neo4j
chmod 0755 "$src/neo4j"
chmod 0644 "$src/neo4j/neo4j.dump"
compose run --rm --no-deps -v "$src/neo4j:/backups:ro" neo4j \
  neo4j-admin database load neo4j --from-path=/backups --overwrite-destination=true
compose up -d --wait neo4j

log "files: model artifacts and embedding cache"
rm -rf "$STATE_DIR/artifacts/models"
cp -R "$src/artifacts/models" "$STATE_DIR/artifacts/models"
if [[ -d "$src/data/models/fastembed" ]]; then
  rm -rf "$STATE_DIR/data/models/fastembed"
  cp -R "$src/data/models/fastembed" "$STATE_DIR/data/models/fastembed"
fi
chown -R riskradar:riskradar "$STATE_DIR/artifacts" "$STATE_DIR/data"

if [[ -L /opt/riskradar/current ]]; then
  log "starting the API"
  systemctl start "$SERVICE"
else
  log "no release installed yet; deploy one to start the API"
fi
log "done"
