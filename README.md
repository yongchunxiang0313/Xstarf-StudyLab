# Xstarf StudyLab

A course-based learning workspace: courses, course materials, source-linked flashcards, study
sessions with missed-card review, quizzes, analytics, and portable backups.

Project 02 of the Xstarf portfolio. Independent of `~/Projects/Xstarf` (Project 00) and
`~/Projects/xstarf-infrastructure` (Project 01); Project 01 handles deployment to AWS.

## Editions

| Version | Edition | Storage | Status |
| --- | --- | --- | --- |
| `v0.1.0-local-first` | Static SPA | Each visitor's browser (`localStorage`) | Released |
| `v0.2.0` | Server edition | PostgreSQL + private file storage, per-user accounts | See `docs/releases/v0.2.0.md` |

The local-first edition has **no accounts, no synchronization, and no server-side storage**.
The server edition stores each account's data on the server; see `docs/server-edition/`.

## Layout

```
apps/web/          presentation — TanStack Start / React (static SPA build)
apps/desktop/      reserved
apps/mobile/       reserved
api/               HTTP interface (server edition)
aios/              reserved optional Agent OS boundary
services/          deterministic business capabilities (server edition)
infrastructure/    deployment, database, storage, tooling, release scripts
docs/              audit, architecture, deployment handover, provenance
```

## Quick start (local-first)

Requires Docker with Buildx. The host does not need Node or Bun.

```sh
make web-install web-check web-test     # Bun 1.4.4 in a container, frozen lockfile
make local-first-up                     # http://127.0.0.1:18510 (image from the v0.1.0 release)
make release-local-first                # artifacts + SHA256SUMS in releases/v0.1.0-local-first/
```

## Quick start (server edition)

```sh
make api-test                           # pytest against a throwaway PostgreSQL (tmpfs)
make server-up                          # secrets, build, migrate, start: http://127.0.0.1:18520
docker compose -f infrastructure/deployment/compose/server.compose.yaml \
  exec api python -m api.cli create-user you@example.com
make server-backup                      # consistent database + file backup in var/backups/
make release-server                     # artifacts + SHA256SUMS in releases/v0.2.0/ (from the tag)
```

## Documentation

- `docs/source-audit.md` — audit of the imported Lovable source
- `docs/architecture.md` — layers, editions, ports
- `docs/deployment/local-first-handover.md` — v0.1 deployment specification for Project 01
- `docs/server-edition/` — server edition: security model and limitations, operations,
  v0.2 deployment handover for Project 01
- `docs/releases/` — release notes, verification results, checksums
- `docs/provenance/` — the original Lovable acceptance report and roadmap
