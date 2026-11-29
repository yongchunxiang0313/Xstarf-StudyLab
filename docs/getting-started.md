# Getting started

StudyLab runs in two ways. Pick one. You do not need any other Xstarf repository.

## Local-first

Learning data stays in your browser.

1. Clone this repository.
2. Load or build the local-first image. The build script is `infrastructure/release/build-local-first.sh`, and it reads the tag `v0.1.0-local-first`.
3. Start it:

```sh
docker compose -f infrastructure/deployment/compose/local-first.compose.yaml up -d
```

4. Open `http://127.0.0.1:18510`.

There is no account. Clearing the site data for that origin deletes the courses.

## Server edition for development

Requirements: Docker Compose and a clone of this repository.

```sh
make server-up
```

The web entry point is `http://127.0.0.1:18520`. PostgreSQL is not published on
the host. The first start creates local secret files and applies migrations
through `0002`.

The example environment leaves registration closed and email disabled. The
sign-in page still shows Create an account, Forgot password, and Resend
verification. Choosing Create an account explains that this server is not
accepting accounts. That is the intended default.

To try registration on a development machine, point the email provider at
`file`, set a capture directory, and set the environment to `development`.
Do not use that combination in a production environment file. The application
rejects a file provider when the environment is production, and it rejects
open registration while email is disabled.

An operator creates the first account with:

```sh
python -m api.cli create-user
```

A password can be replaced, without printing it, with:

```sh
python -m api.cli set-password EMAIL
```

Run those inside the API container, or in an environment that can reach the
same database. Do not run them against a database you do not operate.

## Tests without a long-running server

```sh
make api-test
make web-check web-test web-build
```

`make api-test` builds a test image, runs pytest against a temporary PostgreSQL,
and removes that database.
