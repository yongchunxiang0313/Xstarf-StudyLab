#!/usr/bin/env bash
# Build the server-edition release artifacts from a Git tag (never from the working tree).
#   infrastructure/release/build-server.sh v0.2.0
# Outputs to releases/<tag>/:
#   xstarf-studylab-api-image-<version>.tar.gz    image xstarf-studylab/api:<version> (API, migrations, worker)
#   xstarf-studylab-web-image-<version>.tar.gz    image xstarf-studylab/web:<version> (SPA + /api proxy)
#   xstarf-studylab-server-<version>.tar.gz       deployment bundle: Compose manifest, secret
#                                                 initialization, operations scripts, documentation
#   release.json, SHA256SUMS
# Optional offline caches: var/wheels (Python wheels) and var/cache/toolcache (npm/Bun caches).
set -euo pipefail

TAG="${1:-v0.2.0}"
VERSION="${TAG#v}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOT/releases/$TAG"
API_IMAGE="xstarf-studylab/api:$VERSION"
WEB_IMAGE="xstarf-studylab/web:$VERSION"
NAME="xstarf-studylab-server-$VERSION"

cd "$ROOT"
git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || { echo "tag $TAG not found" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "$OUT already exists; releases are immutable" >&2; exit 1; }
COMMIT="$(git rev-list -n1 "$TAG")"
EPOCH="$(git log -1 --format=%ct "$COMMIT")"
CREATED="$(date -u -d "@$EPOCH" +%Y-%m-%dT%H:%M:%SZ)"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/src"
git archive --format=tar "$COMMIT" | tar -x -C "$WORK/src"
[ -f "$WORK/src/infrastructure/deployment/compose/server.compose.yaml" ] || { echo "$TAG has no server edition" >&2; exit 1; }

args=(--build-arg "VERSION=$VERSION" --build-arg "REVISION=$COMMIT" --build-arg "CREATED=$CREATED")
api_ctx=(); [ -d "$ROOT/var/wheels" ] && api_ctx=(--build-context "wheels=$ROOT/var/wheels")
web_ctx=(); [ -d "$ROOT/var/cache/toolcache" ] && web_ctx=(--build-context "toolcache=$ROOT/var/cache/toolcache")

docker buildx build --load -f "$WORK/src/infrastructure/deployment/api/Dockerfile" "${api_ctx[@]}" "${args[@]}" \
  -t "$API_IMAGE" "$WORK/src"
docker buildx build --load -f "$WORK/src/infrastructure/deployment/web/Dockerfile" "${web_ctx[@]}" "${args[@]}" \
  --build-arg NGINX_CONF=server.conf -t "$WEB_IMAGE" "$WORK/src"

B="$WORK/bundle/$NAME"
mkdir -p "$B/infrastructure/deployment/compose" "$B/infrastructure/operations" "$B/docs"
cp "$WORK/src/infrastructure/deployment/compose/server.compose.yaml" \
   "$WORK/src/infrastructure/deployment/compose/init-secrets.sh" \
   "$WORK/src/infrastructure/deployment/compose/production.env.example" "$B/infrastructure/deployment/compose/"
cp "$WORK/src/infrastructure/operations/"*.sh "$B/infrastructure/operations/"
cp -r "$WORK/src/docs/server-edition" "$B/docs/"
# A release-specific handover (docs/server-edition/<tag>-handover.md) is the bundle's
# DEPLOYMENT.md. Older tags keep docs/server-edition/deployment-handover.md.
HANDOVER="$WORK/src/docs/server-edition/deployment-handover.md"
if [ -f "$WORK/src/docs/server-edition/${TAG}-handover.md" ]; then
  HANDOVER="$WORK/src/docs/server-edition/${TAG}-handover.md"
fi
cp "$HANDOVER" "$B/DEPLOYMENT.md"
printf 'version=%s\ncommit=%s\napi_image=%s\nweb_image=%s\n' "$VERSION" "$COMMIT" "$API_IMAGE" "$WEB_IMAGE" > "$B/VERSION"

mkdir -p "$OUT"
tar --sort=name --mtime="@$EPOCH" --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w' \
  -C "$WORK/bundle" -cf - "$NAME" | gzip -n -9 > "$OUT/$NAME.tar.gz"
docker save "$API_IMAGE" | gzip -n -6 > "$OUT/xstarf-studylab-api-image-$VERSION.tar.gz"
docker save "$WEB_IMAGE" | gzip -n -6 > "$OUT/xstarf-studylab-web-image-$VERSION.tar.gz"

POSTGRES_IMAGE="$(grep -oE 'postgres:[^ ]+@sha256:[a-f0-9]{64}' "$WORK/src/infrastructure/deployment/compose/server.compose.yaml")"
cat > "$OUT/release.json" <<EOF
{
  "product": "xstarf-studylab",
  "edition": "server",
  "version": "$VERSION",
  "git_tag": "$TAG",
  "git_commit": "$COMMIT",
  "created": "$CREATED",
  "images": {
    "api": {"name": "$API_IMAGE", "id": "$(docker image inspect "$API_IMAGE" --format '{{.Id}}')"},
    "web": {"name": "$WEB_IMAGE", "id": "$(docker image inspect "$WEB_IMAGE" --format '{{.Id}}')"},
    "postgres": {"name": "$POSTGRES_IMAGE", "source": "Docker Hub (pulled by digest)"}
  },
  "compose_manifest": "$NAME/infrastructure/deployment/compose/server.compose.yaml",
  "web_container_port": 8080,
  "health": {"liveness": "/healthz", "api": "/api/health", "readiness": "/api/health/ready"},
  "persistence": "PostgreSQL volume <instance>-pgdata and file volume <instance>-storage"
}
EOF
(cd "$OUT" && sha256sum "$NAME.tar.gz" "xstarf-studylab-api-image-$VERSION.tar.gz" \
  "xstarf-studylab-web-image-$VERSION.tar.gz" release.json > SHA256SUMS)
cat "$OUT/SHA256SUMS"
