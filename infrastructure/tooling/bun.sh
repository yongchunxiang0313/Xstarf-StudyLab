#!/usr/bin/env bash
# Run the pinned Bun toolchain inside a container against apps/web.
# The host does not need Bun installed; the npm registry distributes the Bun binary.
set -euo pipefail

BUN_VERSION="${STUDYLAB_BUN_VERSION:-1.4.4}"
NODE_IMAGE="${STUDYLAB_NODE_IMAGE:-node:22-bookworm-slim}"
CACHE_VOLUME="${STUDYLAB_BUN_CACHE_VOLUME:-studylab_bun_cache}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORKDIR="${STUDYLAB_BUN_WORKDIR:-$ROOT/apps/web}"

docker volume inspect "$CACHE_VOLUME" >/dev/null 2>&1 || {
  docker volume create "$CACHE_VOLUME" >/dev/null
  docker run --rm -v "$CACHE_VOLUME":/c alpine:3.22 chown -R "$(id -u):$(id -g)" /c
}

tty_flag=()
[ -t 0 ] && tty_flag=(-it)

exec docker run --rm "${tty_flag[@]}" \
  -u "$(id -u):$(id -g)" \
  -e HOME=/tmp/home -e CI=1 -e npm_config_update_notifier=false \
  -v "$CACHE_VOLUME":/tmp/home \
  -v "$WORKDIR":/app -w /app \
  --network "${STUDYLAB_BUN_NETWORK:-bridge}" \
  "$NODE_IMAGE" npx -y "bun@$BUN_VERSION" "$@"
