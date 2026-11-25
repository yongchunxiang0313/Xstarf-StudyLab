# Xstarf StudyLab

A course-based learning workspace: courses, course materials, source-linked flashcards, study
sessions with missed-card review, quizzes, analytics, and portable backups.

Project 02 of the Xstarf portfolio. Independent of `~/Projects/Xstarf` (Project 00) and
`~/Projects/xstarf-infrastructure` (Project 01); Project 01 handles deployment to AWS.

## Editions

| Version | Edition | Storage | Status |
| --- | --- | --- | --- |
| `v0.1.0-local-first` | Static SPA | Each visitor's browser (`localStorage`) | Released |
| `v0.2.x` | Server edition | PostgreSQL + private file storage, per-user accounts | In development |

The local-first edition has **no accounts, no synchronization, and no server-side storage**.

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
make local-first-up                     # http://127.0.0.1:18510
make release-local-first                # artifacts + SHA256SUMS in releases/v0.1.0-local-first/
```

## Documentation

- `docs/source-audit.md` — audit of the imported Lovable source
- `docs/architecture.md` — layers, editions, ports
- `docs/deployment/local-first-handover.md` — deployment specification for Project 01
- `docs/provenance/` — the original Lovable acceptance report and roadmap
