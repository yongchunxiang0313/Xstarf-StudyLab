# syntax=docker/dockerfile:1.7
# Xstarf StudyLab web: the SPA served by unprivileged nginx. Build context: repository root.
# NGINX_CONF selects the server configuration: server.conf proxies /api/ to the API container.
# (The v0.1 local-first edition is built from its Git tag by infrastructure/release.)
#
# Optional named context "toolcache": a HOME directory holding a previously populated npm cache
# (.npm) and Bun install cache (.bun/install/cache). Both package managers verify integrity
# hashes against the lockfile, so a cache only saves downloads. Without it, packages are fetched
# from the npm registry.
ARG NODE_IMAGE=node:22-bookworm-slim@sha256:6c74791e557ce11fc957704f6d4fe134a7bc8d6f5ca4403205b2966bd488f6b3
ARG NGINX_IMAGE=nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8

FROM scratch AS toolcache

FROM ${NODE_IMAGE} AS build
ARG BUN_VERSION=1.4.4
ENV CI=1 npm_config_update_notifier=false
RUN --mount=type=bind,from=toolcache,target=/toolcache \
    if [ -d /toolcache/.npm ]; then cp -a /toolcache/.npm /root/.npm; fi \
 && npm install -g --prefer-offline "bun@${BUN_VERSION}" \
 && rm -rf /root/.npm \
 && bun --version
WORKDIR /src
COPY apps/web/package.json apps/web/bun.lock apps/web/bunfig.toml ./
RUN --mount=type=bind,from=toolcache,target=/toolcache \
    --mount=type=cache,id=studylab-bun-install,target=/root/.bun/install/cache \
    if [ -d /toolcache/.bun/install/cache ]; then cp -an /toolcache/.bun/install/cache/. /root/.bun/install/cache/; fi \
 && bun install --frozen-lockfile
COPY apps/web/ ./
ARG RUN_CHECKS=1
RUN if [ "$RUN_CHECKS" = "1" ]; then bun run typecheck && bun run test; fi
RUN bun run build
COPY infrastructure/deployment/web/csp.mjs /tools/csp.mjs
RUN node /tools/csp.mjs dist/client/_shell.html > /tmp/security-headers.inc

FROM ${NGINX_IMAGE} AS runtime
ARG VERSION=0.0.0-dev
ARG REVISION=unknown
ARG CREATED=""
ARG NGINX_CONF=server.conf
# Base-image labels describe nginx, not this image, so they are overridden.
LABEL org.opencontainers.image.title="Xstarf StudyLab (web)" \
      org.opencontainers.image.description="StudyLab web app; /api/ is served by the StudyLab API container." \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.created="${CREATED}" \
      org.opencontainers.image.vendor="Xstarf" \
      org.opencontainers.image.source="" \
      org.opencontainers.image.url="" \
      org.opencontainers.image.licenses="" \
      org.opencontainers.image.base.name="${NGINX_IMAGE}" \
      maintainer="Xstarf"
COPY infrastructure/deployment/web/nginx/${NGINX_CONF} /etc/nginx/conf.d/default.conf
COPY infrastructure/deployment/web/nginx/templates/ /etc/nginx/templates/
# The default trusts no gateway; Compose sets the real gateway address.
ENV NGINX_ENVSUBST_OUTPUT_DIR=/tmp \
    NGINX_ENVSUBST_FILTER=^STUDYLAB_ \
    STUDYLAB_TRUSTED_PROXY=127.0.0.1/32
COPY --from=build /tmp/security-headers.inc /etc/nginx/studylab/security-headers.inc
COPY --from=build /src/dist/client/ /usr/share/studylab/html/
USER 101
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
