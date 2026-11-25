# syntax=docker/dockerfile:1.7
# StudyLab API and worker image. Build from the repository root:
#   docker buildx build -f infrastructure/deployment/api/Dockerfile --build-context wheels=var/wheels .
# Without the optional "wheels" context, packages are downloaded from PyPI. Either way every
# package is verified against the hashes in requirements/*.lock.

ARG PYTHON_IMAGE=python:3.12-slim@sha256:1b184a368e3ba023ad06e427f1a01b249a1d9c4ddbe144b122d47a37385a6a66

FROM scratch AS wheels

FROM ${PYTHON_IMAGE} AS deps
COPY requirements/base.lock /tmp/requirements/base.lock
RUN --mount=type=bind,from=wheels,target=/wheels \
    python -m venv /opt/venv \
 && if ls /wheels/*.whl >/dev/null 2>&1; then source="--no-index --find-links /wheels"; else source=""; fi \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --require-hashes --no-deps \
      $source -r /tmp/requirements/base.lock

FROM ${PYTHON_IMAGE} AS runtime
ARG VERSION=dev
ARG REVISION=unknown
ARG CREATED=""
LABEL org.opencontainers.image.title="Xstarf StudyLab (API and worker)" \
      org.opencontainers.image.description="StudyLab API, migrations, and document worker." \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.created="${CREATED}" \
      org.opencontainers.image.vendor="Xstarf"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PATH=/opt/venv/bin:$PATH \
    STUDYLAB_STORAGE_ROOT=/var/lib/studylab/storage
RUN groupadd --system --gid 10001 studylab \
 && useradd --system --uid 10001 --gid studylab --home-dir /nonexistent --shell /usr/sbin/nologin studylab \
 && install -d -o studylab -g studylab -m 700 /var/lib/studylab /var/lib/studylab/storage
COPY --from=deps /opt/venv /opt/venv
WORKDIR /app
COPY alembic.ini ./
COPY api ./api
COPY services ./services
COPY infrastructure/__init__.py infrastructure/config.py infrastructure/worker.py infrastructure/mailer.py ./infrastructure/
COPY infrastructure/database ./infrastructure/database
COPY infrastructure/email ./infrastructure/email
COPY infrastructure/storage ./infrastructure/storage
USER studylab
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"]
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]

FROM runtime AS test
USER root
COPY requirements/dev.lock /tmp/requirements/dev.lock
RUN --mount=type=bind,from=wheels,target=/wheels \
    if ls /wheels/*.whl >/dev/null 2>&1; then source="--no-index --find-links /wheels"; else source=""; fi \
 && pip install --no-cache-dir --disable-pip-version-check --require-hashes --no-deps $source -r /tmp/requirements/dev.lock
COPY tests ./tests
COPY pyproject.toml ./
USER studylab
CMD ["pytest", "-q"]

FROM runtime
