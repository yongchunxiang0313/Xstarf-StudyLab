#!/usr/bin/env bash
# Generate the server edition's database credentials under var/secrets/ (git-ignored), or under
# STUDYLAB_SECRETS_PATH (absolute path) when set, matching server.compose.yaml.
# Existing files are kept, so re-running never changes the credentials of an existing database.
set -euo pipefail

DIR="${STUDYLAB_SECRETS_PATH:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/var/secrets}"
case "$DIR" in /*) ;; *) echo "STUDYLAB_SECRETS_PATH must be an absolute path" >&2; exit 1 ;; esac
mkdir -p "$DIR"
chmod 700 "$DIR"

if [ ! -s "$DIR/postgres_password" ]; then
  (umask 077 && head -c 32 /dev/urandom | base64 | tr -d '/+=\n' > "$DIR/postgres_password")
  echo "created $DIR/postgres_password"
fi
if [ ! -s "$DIR/studylab_database_url" ]; then
  (umask 077 && printf 'postgresql+psycopg://studylab:%s@postgres:5432/studylab' "$(cat "$DIR/postgres_password")" \
    > "$DIR/studylab_database_url")
  echo "created $DIR/studylab_database_url"
fi
# Compose bind-mounts secret files with their host permissions; the containers run as
# non-root users (postgres 70, studylab 10001) and need read access.
# Placeholder so Compose can mount the file before Amazon SES credentials exist.
# Replace the contents with the SES SMTP password before setting STUDYLAB_EMAIL_PROVIDER=smtp.
if [ ! -s "$DIR/studylab_smtp_password" ]; then
  (umask 077 && printf '%s\n' 'not-configured' > "$DIR/studylab_smtp_password")
  echo "created $DIR/studylab_smtp_password (placeholder; replace before enabling email)"
fi
chmod 644 "$DIR/postgres_password" "$DIR/studylab_database_url" "$DIR/studylab_smtp_password"
