# Shared helpers for the StudyLab operations scripts (sourced, not executed).
# The same layout is used in the repository and in the release bundle:
#   <root>/infrastructure/deployment/compose/server.compose.yaml
#   <root>/infrastructure/operations/*.sh
# Environment: the variables documented in server.compose.yaml (STUDYLAB_INSTANCE,
# STUDYLAB_VERSION, STUDYLAB_SECRETS_PATH, ...) select which stack is operated on.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE_FILE="$ROOT/infrastructure/deployment/compose/server.compose.yaml"
INSTANCE="${STUDYLAB_INSTANCE:-xstarf-studylab-server}"

compose() { docker compose -f "$COMPOSE_FILE" "$@"; }
log() { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

# psql against the instance's database (inside the postgres container).
psql_q() { compose exec -T postgres psql -U studylab -d studylab -tAc "$1"; }

running() { [ -n "$(compose ps -q --status running "$1" 2>/dev/null)" ]; }
