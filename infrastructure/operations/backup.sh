#!/usr/bin/env bash
# Consistent backup of a StudyLab server instance: PostgreSQL (pg_dump custom format) and the
# uploaded-file volume, taken while the API and worker are briefly stopped so that database
# records and stored files match exactly. The web container keeps serving the app; API calls
# return 502 for the duration (typically seconds).
#
#   infrastructure/operations/backup.sh [OUTPUT_PARENT_DIR]      (default: var/backups)
#
# Output: <parent>/studylab-<instance>-<UTC timestamp>/ (mode 700) containing
#   database.dump      pg_dump -Fc of the studylab database
#   storage.tar        uploaded files (owner-only permissions preserved)
#   inventory.json     row counts and file verification taken at backup time
#   manifest.json      instance, versions, Alembic revision, timestamps
#   SHA256SUMS
# The backup contains all users' private data. Keep it encrypted at rest and off public hosts.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

PARENT="${1:-$ROOT/var/backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$PARENT/studylab-$INSTANCE-$STAMP"

running postgres || die "postgres of instance $INSTANCE is not running"
umask 077
mkdir -p "$PARENT"
mkdir "$OUT"

restart=()
for svc in api worker mailer; do running "$svc" && restart+=("$svc"); done
resume() {
  if [ "${#restart[@]}" -gt 0 ]; then
    log "restarting ${restart[*]}"
    compose up -d --no-deps --wait "${restart[@]}" >/dev/null 2>&1 \
      || log "WARNING: ${restart[*]} did not become healthy; check 'docker compose ps'"
  fi
}
trap resume EXIT
if [ "${#restart[@]}" -gt 0 ]; then
  log "stopping ${restart[*]} for a consistent snapshot"
  compose stop "${restart[@]}" >/dev/null 2>&1
fi

log "dumping database"
compose exec -T postgres pg_dump -U studylab -d studylab --format=custom --no-owner --no-privileges \
  > "$OUT/database.dump"
REVISION="$(psql_q 'SELECT version_num FROM alembic_version')"

log "archiving uploaded files"
compose run --rm --no-deps -T --entrypoint tar worker \
  -C /var/lib/studylab/storage --exclude=./.tmp -cf - . > "$OUT/storage.tar"

log "verifying database/file consistency"
compose run --rm --no-deps -T api python -m api.cli verify-storage > "$OUT/inventory.json" \
  || die "verify-storage reported inconsistencies; see $OUT/inventory.json"

resume
trap - EXIT

API_IMAGE="$(compose config --images | grep '/api:' | head -1)"
cat > "$OUT/manifest.json" <<EOF
{
  "product": "xstarf-studylab",
  "kind": "server-backup",
  "format": 1,
  "instance": "$INSTANCE",
  "created_at": "$STAMP",
  "api_image": "$API_IMAGE",
  "api_version": "$(docker image inspect "$API_IMAGE" --format '{{index .Config.Labels "org.opencontainers.image.version"}}' 2>/dev/null || true)",
  "alembic_revision": "$REVISION",
  "postgres_server": "$(psql_q 'SHOW server_version' | tr -d '\r')"
}
EOF
(cd "$OUT" && sha256sum database.dump storage.tar inventory.json manifest.json > SHA256SUMS)
log "backup complete: $OUT"
echo "$OUT"
