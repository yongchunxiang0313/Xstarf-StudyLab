# Roadmap

Shipped work is listed first. Later sections are not implemented. Nothing here
is a promise of a date or of a partnership.

## Shipped

- Local-first edition 0.1.0: courses, materials, flashcards, study, quiz, analytics, and import/export in the browser.
- Server edition 0.2.0: PostgreSQL, per-user data, document upload and text extraction, Docker deployment, backups.
- Server edition 0.3.0: accounts, sessions, closed-by-default registration, email verification, password reset, profile, export, deletion, and a mail outbox.
- 0.3.1: official Mono White mark on the existing interface.
- 0.3.2: sign-up and recovery entries stay visible when registration is closed, and an operator can set a password without printing it.

Feature development of the 0.3 line is frozen at 0.3.2. A later version starts
only when the maintainer opens that work.

## Not started

- External identity providers.
- Multi-factor authentication and passkeys.
- Phone verification or SMS.
- Optical character recognition for scanned documents.
- More than one application host, or automatic failover.
- Any payment, donation page, or sponsorship checkout.

## Next milestone

Configure and verify real transactional email for the public site, then decide
whether registration can be opened. That work is operational. It is not a new
product version, and it is not done in this repository by itself.
