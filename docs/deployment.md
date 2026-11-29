# Deployment

This page is the public deployment guide. Operator detail that belongs with a
specific release is under `docs/server-edition/`.

## What gets deployed

A server-edition release is built only from a git tag:

```sh
infrastructure/release/build-server.sh v0.3.2
```

The script refuses to overwrite an existing `releases/<tag>/` directory. It
writes an API image, a web image, a server bundle, `release.json`, and
`SHA256SUMS`. The `releases/` directory is gitignored and is not part of the
public source tree. Operators keep those artifacts outside git.

The bundle is applied with the Compose files in
`infrastructure/deployment/compose/`. The web container is the only process
that should be reachable by browsers. PostgreSQL, the API, the worker, and
the mailer stay on internal networks.

## Configuration

Start from `infrastructure/deployment/compose/production.env.example`.

- `STUDYLAB_PUBLIC_URL` is the origin users type.
- `STUDYLAB_ALLOWED_ORIGINS` is a JSON list.
- `STUDYLAB_REGISTRATION_OPEN` stays `false` until email delivery has been proven.
- `STUDYLAB_EMAIL_PROVIDER` stays `disabled` until an operator sets SMTP.
- Secret files are created on the host. They are not stored in git.

Exact SMTP fields for a future mail setup are in `docs/server-edition/email.md`.
This repository does not create a mail account and does not change DNS.

## Migrations

The API container applies Alembic migrations before it serves. Head of the
0.3.2 line is `0002`. Take the backup described in
`docs/server-edition/operations.md` before an upgrade. Restoring that backup
is the supported way to undo an upgrade that changed the schema. A version
that did not change the schema, such as 0.3.1 or 0.3.2, is rolled back by
starting the previous image.

## What this repository will not do

GitHub Actions builds and tests. It does not deploy. Publishing a commit does
not restart [https://study.xstarf.ai](https://study.xstarf.ai).

Do not put live host addresses, backup contents, or production environment
files into the repository.
