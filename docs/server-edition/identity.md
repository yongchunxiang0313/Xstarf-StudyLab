# Accounts and authentication (v0.3.0)

v0.3.0 extends the v0.2.0 account tables. It does not add a second identity system. Passwords stay
Argon2id, sessions stay opaque tokens stored as SHA-256, and CSRF, the origin check, and the
per-user foreign keys are unchanged.

## What an account can do

| Action | Who | Notes |
| --- | --- | --- |
| Create account | Visitor, only when registration is `open` | Full name, username, email, password, optional phone. No session until the address is verified. |
| Verify email | Holder of the link | Single-use, expires (24 h). The token is in the URL fragment, so it is not sent to the server as a query string. |
| Sign in | Verified, active account | Email address or username. |
| Reset password | Holder of the link | Expires (60 min), single-use. Signs every session out. |
| Change password | Signed-in user | Requires the current password. Other sessions are signed out. |
| Change email | Signed-in user | Confirmation link to the new address. The old address is notified. |
| Profile | Signed-in user | Name, username, optional phone. Phone is stored, never verified, and not used to sign in. |
| Sessions | Signed-in user | List and revoke. |
| Export | Signed-in user | Account, consents, sessions, security events, and the workspace JSON. No password hash and no files. |
| Delete account | Signed-in user | Password plus typing `DELETE`. Removes the account, its rows, and its files. |

Operator commands (`python -m api.cli` in the API container): `create-user` (verified immediately,
optional `--username`), `set-password` (existing account; password from the prompt or stdin,
never printed; signs every session out), `disable-user`, `enable-user`, `send-test-email`.
`set-password` is the recovery path when a reset email cannot be delivered. The procedure is
in `operations.md`. It does not reveal the previous password.

Accounts that already existed at upgrade are marked verified, so they keep signing in by email.

## Rules that do not change

- `STUDYLAB_REGISTRATION_MODE` defaults to `closed`. Open registration is refused at startup unless
  email delivery is configured.
- Unverified accounts get no session and no workspace. A correct password returns
  `email_not_verified` instead of a cookie.
- Registration, resend, and password-reset requests answer the same way whether or not the
  account exists. A taken username is reported, because usernames are public sign-in names.
- Sign-in failures are counted per account and per client address, as in v0.2.0. Registration,
  email requests, and invalid links have their own per-address limits.
- Tokens and session cookies are stored as SHA-256. Email bodies are deleted from the outbox
  after the message is sent or finally fails.
- Security events record the kind of event, address, and user agent. They do not record
  passwords, tokens, or message bodies. Log lines that contain those words are redacted.

## Database

Alembic revision `0002` adds nullable columns on `users` (`username`, `phone`,
`email_verified_at`, `password_changed_at`, `last_login_at`) and the tables `account_tokens`,
`security_events`, `consents`, and `email_outbox`. Existing rows are kept. The upgrade sets
`email_verified_at` from `created_at` for accounts already present.

Downgrade to `0001` drops those columns and tables. Courses, materials, files, and study history
remain, and the v0.2.0 application runs against the downgraded database. Tokens, consents, and
the audit trail from v0.3.0 are not kept.

## Extension points (not implemented)

These are deliberately absent. There are no buttons for them.

- **Google OIDC.** A verified external identity would call `identity.complete_sign_in` after the
  provider assertion is checked. No provider is wired.
- **MFA / passkeys.** A second factor would be required between `authenticate` and
  `issue_session`.
- **Phone verification.** `users.phone` is optional contact data. A later `phone_verified_at`
  column would record a check; SMS is not sent.
