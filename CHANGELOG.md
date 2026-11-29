# Changelog

Versions match the immutable git tags. Dates are the dates of those tags.

## 0.3.2

Sign-in keeps entries for creating an account, resending verification, and
resetting a password when registration is closed. A closed server shows that
message and does not render a registration form. Operators can set a password
from the command line; the password is not printed. Schema remains `0002`.

## 0.3.1

The interface uses the official Mono White Xstarf mark. Behavior and schema
are unchanged from 0.3.0.

## 0.3.0

Server-edition accounts: Argon2id passwords, sessions, registration that is
closed unless opened, email verification, password reset, profile, export,
deletion, and a transactional mail outbox. Schema `0002`.

## 0.2.0

Server edition: PostgreSQL, per-user learning data, document extraction, and
a Docker Compose deployment. Schema `0001`.

## 0.1.0

Local-first web application. Learning data stays in the browser. Tag
`v0.1.0-local-first`.
