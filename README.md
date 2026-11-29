# Xstarf StudyLab

Xstarf StudyLab is an open-source learning application for courses, source materials,
flashcards, study sessions, and quizzes. It can run entirely in one browser, or as a
self-hosted server where each person has an account and the data lives in PostgreSQL.

Official website: [https://study.xstarf.ai](https://study.xstarf.ai)

Source: [https://github.com/yongchunxiang0313/Xstarf-StudyLab](https://github.com/yongchunxiang0313/Xstarf-StudyLab)

Current release: **0.3.2** (schema `0002`). The public website is operated separately
from this repository and is not updated by a commit here.

## Mission

Xstarf StudyLab is part of the Xstarf global open-source initiative. The initiative
exists to advance education, scientific research, technological innovation, and
access to knowledge.

The project is intended to support:

- Accessible education.
- Scientific research.
- Public-interest technology.
- Artificial intelligence safety.
- Open-source software development.
- Global community collaboration.

Students, educators, researchers, developers, universities, and organizations are
welcome. Personalized learning and public educational resources are part of that
work. The application does not call a generative model.

The operating philosophy is nonprofit-oriented, community-driven, and transparent.
Future donations, sponsorships, research grants, and philanthropic contributions are
meant to support that public-interest mission and the reasonable cost of running it.
Surplus is not intended to be distributed as private profit.

Xstarf is not presented here as a registered nonprofit, a charity, or a
tax-exempt organization. Donation collection is not active. Use of the software
does not depend on paying or donating. See [FUNDING.md](FUNDING.md) and
[FINANCIAL_TRANSPARENCY.md](FINANCIAL_TRANSPARENCY.md).

## What you can do today

Two editions ship from this repository. Neither depends on another Xstarf product.

**Local-first** (v0.1.0). A static web application. Courses, materials, flashcards,
study, quizzes, analytics, and import/export stay in that browser. There is no account
and no server database.

**Server edition** (v0.3.2). The same learning workspace, with:

- Accounts, Argon2id password hashing, and server-side sessions.
- Sign-in with an email address or a username.
- Registration that is closed unless an operator opens it.
- Email verification, a resend action, and forgot-password / reset-password.
- Profile, session list, data export, and account deletion.
- An operator command to create a user, set a password, or disable and enable an account, without printing the password.
- Upload of text, Markdown, PDF (text layer only), Word, and PowerPoint files, with extraction into study material.
- A mail outbox. Delivery stays off until an operator sets a provider. A file-capture provider exists for development.

The interface uses the Xstarf Mono White mark: a white star and orbit on a black plate
on light pages, and the same mark without a plate on the dark sidebar.

## Planned, and not built yet

These are named in the code and the operator docs as future work. They are not available:

- Sign-in with Google or any other external identity provider.
- Multi-factor authentication, passkeys, or SMS.
- Phone-number verification.
- Optical character recognition. Scanned PDFs are not read.
- A second host, automatic failover, or a hosted multi-tenant service.
- Donation, payment, or sponsorship collection.

Flashcards are built from the structure of the source text. The application does not
call a generative model.

## Screenshots

The pictures below are from a local demonstration of release 0.3.2. They use the
product's own sample screens and contain no personal account.

![Sign-in, with registration closed](docs/assets/sign-in.png)

![The registration page when the server is not accepting accounts](docs/assets/registration-closed.png)

## Architecture

```
apps/web        React 19, TanStack Start, Vite, Tailwind
api/            FastAPI HTTP surface and the operator CLI
services/       accounts, learning, documents, mail
aios/           reserved package; no separate product is required
infrastructure/ Docker Compose, migrations, release scripts
```

```
browser ──▶ web (nginx) ──▶ api ──▶ PostgreSQL
                              └──▶ worker (extraction) ──▶ private files
                              └──▶ mailer (outbox; idle until configured)
```

The local-first edition is only the web container. PostgreSQL is not started.
Details: [docs/architecture.md](docs/architecture.md).

## Technology

| Area | Choice |
| --- | --- |
| Web | TypeScript, React 19, Vite 8, TanStack Start, Tailwind CSS |
| API | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Passwords | Argon2id |
| Database | PostgreSQL 17 |
| Web server | nginx |
| Tooling | Bun 1.4.4 for the web app, Docker for builds and tests |

## Prerequisites

- Docker, with the Compose plugin.
- Git.
- For web development, the repository script `infrastructure/tooling/bun.sh`. The host Node.js is not required to be Node 22; the script runs Bun in a container.

## Install and run locally

From a clone:

```sh
# Local-first, loopback port 18510, after the image has been loaded or built.
docker compose -f infrastructure/deployment/compose/local-first.compose.yaml up -d

# Server edition tests (PostgreSQL on a tmpfs, thrown away afterwards).
make api-test

# Web typecheck, lint, unit tests, and production build.
make web-check web-test web-build
```

A full server stack, including first-run secrets and migrations:

```sh
make server-up
```

That starts the development server edition on `http://127.0.0.1:18520`.
Registration is closed and email delivery is disabled until the environment file
says otherwise. Step-by-step notes: [docs/getting-started.md](docs/getting-started.md).

## Docker deployment

The server edition is a Compose project: a web container, an API, a worker, a mailer,
and PostgreSQL. Images are built from a git tag by
`infrastructure/release/build-server.sh`. Operators copy the versioned bundle and
start it with the published compose file. There is no automatic deployment from
GitHub Actions.

See [docs/deployment.md](docs/deployment.md) and [docs/server-edition/README.md](docs/server-edition/README.md).

## Environment

Copy `infrastructure/deployment/compose/production.env.example` and fill in the
operator values. Do not commit the filled file. The example leaves registration
closed and the email provider disabled. Opening registration requires a working
email provider; the application refuses the combination of open registration and
disabled mail.

Development can set `STUDYLAB_EMAIL_PROVIDER=file` and a capture directory. That
provider is rejected when `STUDYLAB_ENVIRONMENT=production`.

## Database

Migrations live in `infrastructure/database/versions`. The current head is `0002`.
`make server-up` applies them before the API serves traffic. Tests use a disposable
database. Do not point a development compose file at a production data volume.

## Tests

```sh
make web-check   # tsc and eslint
make web-test    # vitest
make web-build   # production web build
make api-test    # pytest in Docker, then the test database is removed
```

## Development

Branches, reviews, and how to run one service without the others:
[docs/development.md](docs/development.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## API

HTTP routes are the FastAPI application under `api/`. Interactive docs are served
by the API process at `/docs` when that process is reachable. The browser talks to
the API only through the web container's `/api` prefix. Account and mail behavior
is described in [docs/server-edition/identity.md](docs/server-edition/identity.md)
and [docs/server-edition/email.md](docs/server-edition/email.md).

## Security and privacy

Passwords are hashed. Session cookies are HttpOnly. State-changing requests are
checked for origin and a CSRF token. Reset and verification tokens are single-use
and stored only as hashes. The default configuration does not send email and does
not accept public registration.

Report a vulnerability privately. See [SECURITY.md](SECURITY.md).

## Community

Contributions are made by fork, branch, issue, and pull request.
[CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md),
and [GOVERNANCE.md](GOVERNANCE.md) describe how that works. Production branches
are for authorized maintainers.

## Roadmap and releases

[ROADMAP.md](ROADMAP.md) separates shipped work from work that has not started.
[CHANGELOG.md](CHANGELOG.md) lists 0.1.0 through 0.3.2.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

Access to the software does not require a donation.
