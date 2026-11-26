# Transactional email

StudyLab sends mail through one interface (`infrastructure/email`). The API only inserts a row in
`email_outbox`, in the same transaction as the account change. The `mailer` service delivers the
row. It is the only service with a path to the internet (the `egress` network).

| `STUDYLAB_EMAIL_PROVIDER` | Behaviour |
| --- | --- |
| `disabled` | Default. Rows are stored as failed and nothing is sent. Registration cannot be opened. |
| `smtp` | Authenticated SMTP. This is the production provider, aimed at Amazon SES. |
| `file` | Development only. Writes one `.eml` per message under `STUDYLAB_EMAIL_CAPTURE_DIR`. Refused when `STUDYLAB_ENVIRONMENT=production`. |
| `memory` | Tests only. Also refused in production. |

Temporary SMTP failures retry up to `STUDYLAB_EMAIL_MAX_ATTEMPTS` (5) with backoff. A rejected
recipient is not retried. Each address receives at most 5 messages an hour.

Messages: verify email, reset password, confirm a new address, and notices for an existing
account, a password change, an email change, and account deletion.

## What Project 01 configures

StudyLab does not create a mail account, change DNS, or open registration. Project 01 supplies
these values in the production env file and the secrets directory. Registration stays `closed`
until the owner asks to open it, and opening it requires `STUDYLAB_EMAIL_PROVIDER=smtp`.

| Setting | Production value |
| --- | --- |
| `STUDYLAB_EMAIL_PROVIDER` | `smtp` |
| `STUDYLAB_SMTP_HOST` | `email-smtp.us-east-1.amazonaws.com` (or the region SES shows) |
| `STUDYLAB_SMTP_PORT` | `587` |
| `STUDYLAB_SMTP_SECURITY` | `starttls` |
| `STUDYLAB_SMTP_USERNAME` | the SES SMTP user name, not an ordinary access key |
| `STUDYLAB_EMAIL_FROM` | an address on the verified domain, for example `Xstarf StudyLab <no-reply@study.xstarf.ai>` |
| `STUDYLAB_PUBLIC_URL` | `https://study.xstarf.ai` |
| `STUDYLAB_REGISTRATION_MODE` | `closed` until the owner opens it |
| Secret file `studylab_smtp_password` | the SES SMTP password, mode 600, not in Git |

`init-secrets.sh` creates `studylab_smtp_password` with the contents `not-configured` so Compose
can mount it. Replace that contents before setting the provider to `smtp`. The mailer is the
only container that needs outbound TCP 587. `smtp_security=none`, `file`, and `memory` are
rejected when `STUDYLAB_ENVIRONMENT=production`.

Local verification uses the capture provider, which production refuses:

| Setting | Local value |
| --- | --- |
| `STUDYLAB_ENVIRONMENT` | `development` |
| `STUDYLAB_EMAIL_PROVIDER` | `file` |
| `STUDYLAB_EMAIL_CAPTURE_DIR` | a directory the mailer can write (for example `/tmp/mail-capture`) |
| `STUDYLAB_PUBLIC_URL` | the local origin, including the port |
| `STUDYLAB_EMAIL_FROM` | any address containing `@` |

Each message becomes one `.eml` file. The verification and reset links are in those files.
Do not copy the files or the tokens into logs, tickets, or release notes.

## Amazon SES (production proposal)

No SES resources are created by this repository. The owner decides the region and creates them.
The steps below use **us-east-1** and the identity **study.xstarf.ai**. The tokens in the DKIM
records are issued by SES and are not known until the identity is created, so they are shown as
placeholders.

1. In SES, verify the domain identity `study.xstarf.ai`. SES shows three DKIM CNAMEs. Publish
   them at the DNS host (Project 01 / Namecheap), for example:

   | Name | Type | Value |
   | --- | --- | --- |
   | `<token1>._domainkey.study` | CNAME | `<token1>.dkim.amazonses.com` |
   | `<token2>._domainkey.study` | CNAME | `<token2>.dkim.amazonses.com` |
   | `<token3>._domainkey.study` | CNAME | `<token3>.dkim.amazonses.com` |

2. Custom MAIL FROM (recommended): subdomain `mail.study.xstarf.ai`.

   | Name | Type | Value |
   | --- | --- | --- |
   | `mail.study` | MX | `10 feedback-smtp.us-east-1.amazonses.com` |
   | `mail.study` | TXT | `v=spf1 include:amazonses.com -all` |

3. SPF on the domain that appears in the From address. If From is `@study.xstarf.ai` and MAIL
   FROM is the custom subdomain, the SPF record that matters is the one on `mail.study`. Do not
   publish a second SPF TXT on the same name.

4. DMARC on the organizational domain:

   `study.xstarf.ai TXT "v=DMARC1; p=quarantine; rua=mailto:dmarc@xstarf.ai; adkim=s; aspf=s"`

   Start with `p=none` if you want a report-only period first.

5. Leave the SES account out of the sandbox (production access) or mail to arbitrary users is
   rejected. This is an AWS account request, not a StudyLab setting.

6. Create SMTP credentials in the SES console (an IAM user that can send). They are not an
   ordinary access key.

   | Setting | Value |
   | --- | --- |
   | `STUDYLAB_EMAIL_PROVIDER` | `smtp` |
   | `STUDYLAB_SMTP_HOST` | `email-smtp.us-east-1.amazonaws.com` |
   | `STUDYLAB_SMTP_PORT` | `587` |
   | `STUDYLAB_SMTP_SECURITY` | `starttls` |
   | `STUDYLAB_SMTP_USERNAME` | the SES SMTP user name |
   | `STUDYLAB_EMAIL_FROM` | an address on the verified domain |
   | `STUDYLAB_PUBLIC_URL` | `https://study.xstarf.ai` |

   Put the SMTP password in the secrets file `studylab_smtp_password` (mode 600, not in Git).
   `init-secrets.sh` creates that file with the contents `not-configured` so Compose can mount
   it; replace the contents before setting the provider to `smtp`.

7. The host must allow the mailer container outbound TCP 587. Confirm with
   `python -m api.cli send-test-email you@example.com` inside the API container only after the
   owner has authorized a real delivery. Until then, use `STUDYLAB_EMAIL_PROVIDER=file` on a
   development instance.

`smtp_security=none` and the capture providers are rejected when the environment is production.
