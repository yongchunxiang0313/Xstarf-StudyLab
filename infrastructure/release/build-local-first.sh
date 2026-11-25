#!/usr/bin/env bash
# Build the local-first release artifacts from a Git tag (never from the working tree).
#   infrastructure/release/build-local-first.sh v0.1.0-local-first
# Outputs to releases/<tag>/:
#   xstarf-studylab-web-<version>.tar.gz        static site + reference nginx config
#   xstarf-studylab-web-image-<version>.tar.gz  OCI image (docker save) of the same build
#   release.json, SHA256SUMS
set -euo pipefail

TAG="${1:-v0.1.0-local-first}"
VERSION="${TAG#v}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$ROOT/releases/$TAG"
IMAGE="xstarf-studylab/web-local-first:$VERSION"
NAME="xstarf-studylab-web-$VERSION"

cd "$ROOT"
git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || { echo "tag $TAG not found" >&2; exit 1; }
COMMIT="$(git rev-list -n1 "$TAG")"
EPOCH="$(git log -1 --format=%ct "$COMMIT")"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"; docker rm -f "studylab-release-$$" >/dev/null 2>&1 || true' EXIT
mkdir -p "$WORK/src"
git archive --format=tar "$COMMIT" | tar -x -C "$WORK/src"
[ -f "$WORK/src/infrastructure/deployment/web/Dockerfile.local-first" ] || {
  echo "$TAG is not a local-first release (only the v0.1 line is)" >&2
  exit 1
}

cache_args=()
[ -d "$ROOT/var/cache/toolcache" ] && cache_args=(--build-context "toolcache=$ROOT/var/cache/toolcache")

docker buildx build --load \
  -f "$WORK/src/infrastructure/deployment/web/Dockerfile.local-first" \
  "${cache_args[@]}" \
  --build-arg "VERSION=$VERSION" --build-arg "REVISION=$COMMIT" \
  --build-arg "CREATED=$(date -u -d "@$EPOCH" +%Y-%m-%dT%H:%M:%SZ)" \
  -t "$IMAGE" "$WORK/src"

mkdir -p "$WORK/bundle/$NAME/nginx" "$OUT"
docker create --name "studylab-release-$$" "$IMAGE" >/dev/null
docker cp "studylab-release-$$:/usr/share/studylab/html" "$WORK/bundle/$NAME/html"
docker cp "studylab-release-$$:/etc/nginx/studylab/security-headers.inc" "$WORK/bundle/$NAME/nginx/"
cp "$WORK/src/infrastructure/deployment/web/nginx/local-first.conf" "$WORK/bundle/$NAME/nginx/studylab.conf"
cp "$WORK/src/docs/deployment/local-first-handover.md" "$WORK/bundle/$NAME/DEPLOYMENT.md"
printf 'version=%s\ncommit=%s\nimage=%s\n' "$VERSION" "$COMMIT" "$IMAGE" > "$WORK/bundle/$NAME/VERSION"

tar --sort=name --mtime="@$EPOCH" --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w' \
  -C "$WORK/bundle" -cf - "$NAME" | gzip -n -9 > "$OUT/$NAME.tar.gz"
docker save "$IMAGE" | gzip -n -6 > "$OUT/xstarf-studylab-web-image-$VERSION.tar.gz"

IMAGE_ID="$(docker image inspect "$IMAGE" --format '{{.Id}}')"
cat > "$OUT/release.json" <<EOF
{
  "product": "xstarf-studylab",
  "edition": "local-first",
  "version": "$VERSION",
  "git_tag": "$TAG",
  "git_commit": "$COMMIT",
  "image": "$IMAGE",
  "image_id": "$IMAGE_ID",
  "container_port": 8080,
  "health_path": "/healthz",
  "persistence": "browser localStorage only; no server-side data"
}
EOF
(cd "$OUT" && sha256sum "$NAME.tar.gz" "xstarf-studylab-web-image-$VERSION.tar.gz" release.json > SHA256SUMS)
cat "$OUT/SHA256SUMS"
