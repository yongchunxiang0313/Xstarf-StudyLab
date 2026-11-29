# Development

## Layout

| Path | Role |
| --- | --- |
| `apps/web` | The interface. Routes, study features, and the account screens. |
| `api` | HTTP routes, schemas, and the operator CLI. |
| `services` | Account, learning, document, and mail behavior. |
| `aios` | Present so the layout stays stable. It is not a separate product and nothing else in the repository imports a requirement on one. |
| `infrastructure` | Compose files, Dockerfiles, migrations, release scripts. |
| `tests` | Backend tests. |
| `docs` | Operator and contributor documentation. |

## Web

The supported toolchain is `infrastructure/tooling/bun.sh`, which runs Bun 1.4.4.
From the repository root:

```sh
make web-check
make web-test
make web-build
```

The Vite dev server, when you need it, is started with that same Bun. The
usual loopback port is 18515. It is a development server only.

Lint currently reports existing `react-refresh` warnings in a few interface
files. The lint command exits 0. Do not treat a new warning as a reason to
redesign a page.

## API

```sh
make api-test
```

Tests use `infrastructure/deployment/compose/test.compose.yaml`. The database
is in a tmpfs and is discarded. Test fixtures use example addresses and fixed
passphrases that exist only in the test process.

Migrations are in `infrastructure/database/versions`. A schema change needs a
new revision, a test, and a note in the server-edition docs. Downgrading `0002`
to `0001` drops account columns and tables. It is not an automatic rollback.

## What a change should preserve

- The visual design and the navigation that already work.
- API fields that a shipped client sends. The sign-in body is `{identifier, password}`.
- Registration closed and email disabled in every committed example.
- Independence from other Xstarf repositories.

## Before a pull request

Run the web commands and `make api-test` when the change can affect them.
Say in the pull request which commands you ran.
