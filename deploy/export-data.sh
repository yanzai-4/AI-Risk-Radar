#!/usr/bin/env bash
# Export the local Risk Radar data for the first production install (run on the dev box from the
# repo root, with `docker compose up -d` running). Writes one tarball under artifacts/deploy-export/
# (git-ignored):
#
#   mysql/risk_radar.sql.gz          mysqldump of the risk_radar database
#   qdrant/<collection>.snapshot     one snapshot per application collection (incidents__*,
#                                    mitigations__*, onet__*, atlas__*, disclosures__*)
#   neo4j/neo4j.dump                 neo4j-admin dump of the graph (Neo4j is stopped briefly)
#   artifacts/models/                trained classifier artifacts (<version>.joblib), read by the API
#   data/models/fastembed/           cached embedding model, so the host never downloads it
#
# Usage: deploy/export-data.sh            (Git Bash on Windows works; needs docker and curl)
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
export MSYS_NO_PATHCONV=1

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
readonly STAMP
readonly OUT_ROOT=artifacts/deploy-export
readonly OUT="$OUT_ROOT/riskradar-data-$STAMP"
readonly QDRANT=http://127.0.0.1:6333
readonly NEO4J_IMAGE=neo4j:2026.10.2-community
readonly PREFIXES=("incidents__" "mitigations__" "onet__" "atlas__" "disclosures__")

log() { printf '[export-data] %s\n' "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

# Return a path docker on this OS can bind-mount.
host_path() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else printf '%s\n' "$1"; fi
}

# Run the repo's Python (JSON parsing without jq).
py() {
  if [[ -x .venv/Scripts/python.exe ]]; then .venv/Scripts/python.exe "$@"
  elif [[ -x .venv/bin/python ]]; then .venv/bin/python "$@"
  else python3 "$@"; fi
}

git check-ignore -q "$OUT_ROOT/x" || die "$OUT_ROOT is not git-ignored"
command -v docker >/dev/null || die "docker not found"
mkdir -p "$OUT/mysql" "$OUT/qdrant" "$OUT/neo4j" "$OUT/artifacts" "$OUT/data/models"

log "mysql dump"
docker exec risk-radar-mysql sh -c 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" \
  --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF --routines \
  --default-character-set=utf8mb4 --databases risk_radar' |
  gzip -9 >"$OUT/mysql/risk_radar.sql.gz"
[[ $(gzip -cd "$OUT/mysql/risk_radar.sql.gz" | head -c 4096 | wc -c) -gt 0 ]] || die "empty mysql dump"

log "qdrant snapshots"
collections="$(curl -fsS "$QDRANT/collections" |
  py -c 'import json,sys; print("\n".join(c["name"] for c in json.load(sys.stdin)["result"]["collections"]))' | tr -d '\r')"
exported=0
declare -A matched=()
while IFS= read -r name; do
  keep=0
  for prefix in "${PREFIXES[@]}"; do
    if [[ "$name" == "$prefix"* ]]; then keep=1; matched[$prefix]=1; fi
  done
  ((keep)) || continue
  snap="$(curl -fsS -X POST "$QDRANT/collections/$name/snapshots?wait=true" |
    py -c 'import json,sys; print(json.load(sys.stdin)["result"]["name"])' | tr -d '\r')"
  curl -fsS -o "$OUT/qdrant/$name.snapshot" "$QDRANT/collections/$name/snapshots/$snap"
  curl -fsS -X DELETE "$QDRANT/collections/$name/snapshots/$snap" >/dev/null
  log "  $name"
  exported=$((exported + 1))
done <<<"$collections"
((exported > 0)) || die "no application collections found in Qdrant"
for prefix in "${PREFIXES[@]}"; do
  [[ -n "${matched[$prefix]:-}" ]] || die "no Qdrant collection with prefix $prefix (run the ingestion pipeline first)"
done

log "neo4j dump (stopping neo4j briefly)"
docker compose stop neo4j >/dev/null
trap 'docker compose start neo4j >/dev/null' EXIT
docker run --rm \
  -v risk-radar_neo4j-data:/data \
  -v "$(host_path "$PWD/$OUT/neo4j"):/backups" \
  "$NEO4J_IMAGE" neo4j-admin database dump neo4j --to-path=/backups --overwrite-destination=true
docker compose start neo4j >/dev/null
trap - EXIT
[[ -s "$OUT/neo4j/neo4j.dump" ]] || die "neo4j dump missing"

log "model artifacts and embedding cache"
[[ -d artifacts/models ]] || die "artifacts/models missing (run the ingestion pipeline first)"
cp -R artifacts/models "$OUT/artifacts/models"
if [[ -d data/models/fastembed ]]; then
  cp -R data/models/fastembed "$OUT/data/models/fastembed"
else
  log "warning: data/models/fastembed missing; the host will download the embedding model"
fi

log "packing"
tar -C "$OUT_ROOT" -cf "$OUT.tar" "$(basename "$OUT")"
rm -rf "$OUT"
log "wrote $OUT.tar ($(du -h "$OUT.tar" | cut -f1))"
log "copy it to the host, e.g.: scp $OUT.tar ubuntu@3.23.204.127:/tmp/"
