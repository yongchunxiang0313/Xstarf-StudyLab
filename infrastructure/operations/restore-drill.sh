#!/usr/bin/env bash
# Restore drill: restores a backup into a separate, throwaway instance (own project, volumes,
# networks, secrets, and loopback port) and checks it end to end. The primary instance is not
# touched. The drill instance is removed afterwards unless --keep is given.
#
#   infrastructure/operations/restore-drill.sh BACKUP_DIR [--keep]
#
# Optional: DRILL_EMAIL / DRILL_PASSWORD of an account in the backup to also test sign-in and
# reading the workspace through the drill instance's web entry point.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP="${1:?usage: restore-drill.sh BACKUP_DIR [--keep]}"
KEEP="${2:-}"

export STUDYLAB_INSTANCE="${DRILL_INSTANCE:-xstarf-studylab-drill}"
export STUDYLAB_SERVER_PORT="${DRILL_PORT:-18529}"
export STUDYLAB_BIND_ADDRESS=127.0.0.1
export STUDYLAB_EDGE_SUBNET=10.231.54.0/28 STUDYLAB_EDGE_WEB_ADDRESS=10.231.54.10
export STUDYLAB_PUBLIC_SUBNET=10.231.55.0/28 STUDYLAB_TRUSTED_PROXY=10.231.55.1
source "$HERE/common.sh"
export STUDYLAB_SECRETS_PATH="$ROOT/var/drill/$STUDYLAB_INSTANCE/secrets"
[ "$INSTANCE" != "xstarf-studylab-server" ] || die "the drill must not use the primary instance name"

cleanup() {
  if [ "$KEEP" != "--keep" ]; then
    log "removing drill instance $INSTANCE"
    compose down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$ROOT/var/drill/$INSTANCE"
  fi
}
trap cleanup EXIT

"$ROOT/infrastructure/deployment/compose/init-secrets.sh" >/dev/null
"$HERE/restore.sh" "$BACKUP"

BASE="http://127.0.0.1:$STUDYLAB_SERVER_PORT"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/health/ready")" = 200 ] || die "drill readiness failed"
log "drill instance ready at $BASE"
if [ -n "${DRILL_EMAIL:-}" ]; then
  headers="$(mktemp)"
  curl -s -D "$headers" -o /dev/null -H 'Content-Type: application/json' -H "Origin: $BASE" \
    -d "$(python3 -c 'import json,os;print(json.dumps({"email":os.environ["DRILL_EMAIL"],"password":os.environ["DRILL_PASSWORD"]}))')" \
    "$BASE/api/v1/auth/login"
  cookie="$(grep -i '^set-cookie:' "$headers" | head -1 | sed -E 's/^[^:]+: *([^;]+);.*/\1/' | tr -d '\r')"
  rm -f "$headers"
  [ -n "$cookie" ] || die "drill sign-in failed for $DRILL_EMAIL"
  curl -s -H "Cookie: $cookie" "$BASE/api/v1/workspace" | python3 -c '
import json, sys
d = json.load(sys.stdin)
print("signed in to drill: %d courses, %d materials, %d cards" % (len(d["courses"]), len(d["materials"]), len(d["cards"])))'
fi
log "restore drill passed"
