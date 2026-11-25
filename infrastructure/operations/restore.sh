#!/usr/bin/env bash
# Restore a backup made by backup.sh into a StudyLab server instance whose volumes are new and
# empty (a fresh host, or an isolated drill instance). It refuses to touch an instance that
# already holds StudyLab data; to replace a live instance, stop it and move its volumes aside
# first (see docs/server-edition/operations.md).
#
#   infrastructure/operations/restore.sh BACKUP_DIR
#
# Prerequisites: images loaded, secrets initialized (init-secrets.sh) for this instance.
# Steps: verify checksums -> start PostgreSQL only -> pg_restore -> unpack files ->
# migrate to the running version -> verify-storage against the backup inventory, before the
# worker can finish a queued job -> start the full stack.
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

log "upgrading the restored database to this version"
compose run --rm --no-deps -T migrate >/dev/null

log "verifying restored data against the backup inventory"
REPORT="$(mktemp)"
trap 'rm -f "$REPORT" "$REPORT.err"' EXIT
# Migrate has run, so a v0.2.0 backup is schema 0002 before this comparison. The worker has not
# started: a queued extraction still in the backup must not be counted as restore drift.
compose run --rm --no-deps -T api python -m api.cli verify-storage > "$REPORT" 2>"$REPORT.err" \
  || die "restored files are inconsistent: $(cat "$REPORT" "$REPORT.err")"
python3 - "$BACKUP/inventory.json" "$REPORT" <<'EOF'
import json, sys
before = json.load(open(sys.argv[1]))
report = open(sys.argv[2]).read()
after = json.loads(report[report.index("{") :])
# Compared before the API and worker start, so these match the stopped snapshot the backup took.
volatile = {"user_sessions", "login_attempts", "processing_jobs"}
diff = {t: (n, after["rows"].get(t)) for t, n in before["rows"].items() if t not in volatile and after["rows"].get(t) != n}
if diff or after["files_verified"] != before["files_verified"]:
    sys.exit(f"restored data differs from backup: rows {diff}, files {before['files_verified']} -> {after['files_verified']}")
print(f"verified: {sum(n for t, n in after['rows'].items() if t not in volatile)} rows in "
      f"{len(after['rows'])} tables, {after['files_verified']} files with matching SHA-256")
EOF
log "starting the full stack"
compose up -d --wait >/dev/null
log "restore complete for instance $INSTANCE"
