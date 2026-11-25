#!/usr/bin/env bash
# Restore a backup made by backup.sh into a StudyLab server instance whose volumes are new and
# empty (a fresh host, or an isolated drill instance). It refuses to touch an instance that
# already holds StudyLab data; to replace a live instance, stop it and move its volumes aside
# first (see docs/server-edition/operations.md).
#
#   infrastructure/operations/restore.sh BACKUP_DIR
#
# Prerequisites: images loaded, secrets initialized (init-secrets.sh) for this instance.
# Steps: verify checksums -> start PostgreSQL only -> pg_restore -> unpack files -> start the
# full stack (migrations upgrade an older backup) -> verify-storage and compare with the backup.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

BACKUP="${1:?usage: restore.sh BACKUP_DIR}"
BACKUP="$(cd "$BACKUP" && pwd)"
for f in database.dump storage.tar inventory.json manifest.json SHA256SUMS; do
  [ -f "$BACKUP/$f" ] || die "missing $f in $BACKUP"
done
log "verifying checksums"
(cd "$BACKUP" && sha256sum --quiet -c SHA256SUMS) || die "checksum verification failed"

log "starting postgres for instance $INSTANCE"
compose up -d --wait postgres >/dev/null
if [ "$(psql_q "SELECT to_regclass('public.alembic_version') IS NOT NULL")" = "t" ]; then
  die "instance $INSTANCE already contains a StudyLab database; refusing to overwrite it"
fi
if [ -n "$(compose run --rm --no-deps -T --entrypoint find worker /var/lib/studylab/storage -mindepth 1 -maxdepth 1 ! -name .tmp)" ]; then
  die "instance $INSTANCE file storage is not empty; refusing to overwrite it"
fi

log "restoring database"
compose exec -T postgres pg_restore -U studylab -d studylab --no-owner --no-privileges --exit-on-error \
  < "$BACKUP/database.dump"
log "restoring uploaded files"
compose run --rm --no-deps -T --entrypoint tar worker -C /var/lib/studylab/storage -xpf - < "$BACKUP/storage.tar"

log "starting the full stack"
compose up -d --wait >/dev/null

log "verifying restored data against the backup inventory"
REPORT="$(mktemp)"
trap 'rm -f "$REPORT"' EXIT
compose exec -T api python -m api.cli verify-storage > "$REPORT" || die "restored files are inconsistent: $(cat "$REPORT")"
python3 - "$BACKUP/inventory.json" "$REPORT" <<'EOF'
import json, sys
before, after = (json.load(open(p)) for p in sys.argv[1:3])
# Sessions, login attempts and jobs may legitimately change once the restored API is running.
volatile = {"user_sessions", "login_attempts", "processing_jobs"}
diff = {t: (n, after["rows"].get(t)) for t, n in before["rows"].items() if t not in volatile and after["rows"].get(t) != n}
if diff or after["files_verified"] != before["files_verified"]:
    sys.exit(f"restored data differs from backup: rows {diff}, files {before['files_verified']} -> {after['files_verified']}")
print(f"verified: {sum(n for t, n in after['rows'].items() if t not in volatile)} rows in "
      f"{len(after['rows'])} tables, {after['files_verified']} files with matching SHA-256")
EOF
log "restore complete for instance $INSTANCE"
