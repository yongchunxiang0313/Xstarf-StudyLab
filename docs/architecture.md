# Architecture

StudyLab is an independent product. It shares architectural principles with the other Xstarf
projects but no code, containers, databases, credentials, networks, or volumes.

## Layers

| Layer | Directory | Responsibility | May depend on |
| --- | --- | --- | --- |
| Presentation | `apps/` | Web UI (`apps/web`); desktop and mobile reserved | `/api` over HTTP only |
| HTTP interface | `api/` | FastAPI routers, request/response schemas, auth dependencies, error mapping | `services/` |
| Agent OS boundary | `aios/` | Reserved, optional. StudyLab works without it | public `/api` only |
| Business capabilities | `services/` | Deterministic domain logic: identity, courses, materials, documents, flashcards, study, quizzes, analytics, backup | `infrastructure/` ports |
| Infrastructure | `infrastructure/` | Database models and migrations, file storage, configuration, deployment, tooling | external systems |

Dependencies point downward only. `services/` never imports FastAPI; `api/` never issues SQL
directly; `apps/` never knows about PostgreSQL or file paths.

## Editions

### v0.1.x — local-first (released)

```
browser ──HTTP──▶ nginx (static files, CSP) ── no server state
   └── localStorage: xstarf-studylab-v1 (whole workspace JSON)
```

- The web app is the only layer in use. `services/`, `api/`, and `infrastructure/database` are
  not involved. Data never leaves the browser.
- Build: TanStack Start in SPA mode → `dist/client/_shell.html` + hashed `/assets`.

### v0.2.x — server edition

```
browser ──HTTPS──▶ gateway ──▶ web (nginx: SPA + /api reverse proxy)
                                   └──▶ api (FastAPI/uvicorn) ──▶ PostgreSQL
                                   worker (document extraction) ──▶ private file storage volume
                                   mailer (transactional email outbox)
```

v0.3 adds accounts, sessions, registration, email verification, and password recovery.
The mailer sends nothing until an operator configures a provider. Described in
`docs/server-edition/README.md`.

StudyLab does not import or require any other Xstarf product. Another product may call
the HTTP API documented here; that integration is optional.

## Ports (loopback only on the development host)

| Port | Use |
| --- | --- |
| 18510 | Local-first release container |
| 18515 | Vite development server |
| 18520 | Server edition web entry point (SPA + `/api`) |
| 18529 | Restore-drill instance (temporary) |

PostgreSQL and the API are never published on the host in the server edition.
