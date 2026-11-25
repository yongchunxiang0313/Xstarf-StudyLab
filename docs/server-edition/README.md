# StudyLab server edition (v0.2.x)

The server edition keeps every user's courses, materials, uploaded documents, flashcards, study
history, and quiz results in PostgreSQL and a private file volume on the server, behind
per-user accounts. It reuses the v0.1 web app's design and eight modules (Overview, My Courses,
Course Materials, Flashcards, Study Mode, Quiz Mode, Analytics, Settings).

- Operations (backup, restore, upgrade, rollback, accounts): [operations.md](operations.md)
- Deployment handover for Project 01: [deployment-handover.md](deployment-handover.md)

## Where data lives

| Edition | Learning data | Uploaded files | Accounts | Sync across devices |
| --- | --- | --- | --- | --- |
| v0.1 local-first | The visitor's browser (`localStorage`, per origin) | Not supported (pasted text only) | None | No |
| v0.2 server | PostgreSQL volume `<instance>-pgdata`, rows scoped to the owning account | File volume `<instance>-storage`, private, served only to the owner | Operator-created accounts | Yes, for the same account |

The server edition never reads or writes browser storage on its own. Settings → "Data saved in
this browser" lets a signed-in user copy local-first data from the same origin into the account
on request. The browser copy is left untouched, and importing the same data twice is detected and
rejected. Data from a different origin (another hostname or port) is not visible to the page;
users move it with Settings → Export JSON in the old edition and Import JSON in the new one.

When the server is unreachable, the app shows "StudyLab is unavailable" with a Retry button. It
never falls back to browser data or demo data.

## Architecture

```
browser ──HTTPS──▶ gateway (Project 01) ──HTTP──▶ web :8080  nginx: SPA, CSP, /api proxy
                                                     │ edge network (internal)
                                                     ▼
                                                  api :8000  FastAPI/uvicorn
                                                     │ backend network (internal)
                                      ┌──────────────┼──────────────┐
                                      ▼              ▼              ▼
                                  PostgreSQL 17   worker        file volume
                                  (pgdata)        (extraction)  (storage)
```

| Layer | Server-edition content |
| --- | --- |
| `apps/web` | Same UI; typed `/api` client (`api.ts`), sign-in screen, server-backed actions |
| `api/` | Routers, Pydantic schemas (camelCase JSON), session/CSRF dependencies, error mapping, admin CLI |
| `aios/` | Reserved and optional; nothing depends on it |
| `services/` | Identity, courses, materials and documents, flashcards, study, quizzes, analytics, backup |
| `infrastructure/` | SQLAlchemy models, Alembic migrations, filesystem storage, worker, Compose, release and operations scripts |

Containers: `postgres` (official image, pinned by digest), `migrate` (one-shot
`alembic upgrade head`), `api`, `worker` (same image as the API), and `web`. Only `web`
publishes a port, on `127.0.0.1` by default.

## Security model

- **Accounts.** Registration is closed by default (`STUDYLAB_REGISTRATION_MODE=closed`); the
  operator creates accounts with the admin CLI. Passwords: at least 10 characters, Argon2id hashes.
- **Sessions.** 256-bit random tokens in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie scoped
  to `/api`. Only the SHA-256 of the token is stored. Idle expiry 7 days, absolute 30 days.
  Changing the password ends all other sessions; disabling an account ends all of its sessions.
- **CSRF.** Every state-changing request needs the per-session `X-CSRF-Token` header (compared
  in constant time), and its `Origin` must be in `STUDYLAB_ALLOWED_ORIGINS` or match `Host`.
- **Sign-in throttling.** 10 failures per email or 50 failures per client address within 15
  minutes return 429. Throttled attempts are not counted.
- **Client addresses.** The web container takes the client address from `X-Forwarded-For` only
  when the connection comes from `STUDYLAB_TRUSTED_PROXY`, and only the last entry (the one the
  gateway appended). It passes a single address to the API, which trusts forwarded headers only
  from the web container's fixed address on the internal edge network. Clients cannot choose
  their address, and clients behind the gateway are throttled individually.
- **Isolation.** Every query is scoped to the signed-in account, and composite foreign keys
  `(owner_id, id)` make cross-account references impossible at the database level. Another
  account's IDs return 404.
- **Uploads.** Allow-list `.pdf .docx .pptx .txt .md .markdown`, confirmed by content (PDF
  header, OOXML parts, no binary data in text). 20 MB per file, 200 MB per account. Files are
  stored under random names outside any web root. They are only downloadable by their owner,
  as `application/octet-stream` attachments with `Content-Security-Policy: sandbox` and `nosniff`.
- **Extraction.** Runs in a child process of the worker with CPU-time, address-space (768 MB),
  page, and character limits. Decompressed sizes are bounded (zip bombs), and XML containing
  `DOCTYPE` or `ENTITY` declarations is rejected. Text layers only.
- **Containers.** Non-root users, read-only root filesystems, all capabilities dropped,
  `no-new-privileges`, and memory and CPU limits. PostgreSQL, the API, and the worker have no
  published ports, and the backend and edge networks are internal.
- **Secrets.** The database password and URL are Compose secrets (files) created by
  `init-secrets.sh` outside the repository. They are never in Git, images, release bundles, or
  environment variables.
- **Responses.** API responses are `Cache-Control: no-store`. The SPA has a hash-based CSP,
  `frame-ancestors 'none'`, and `nosniff`.

## Known limitations

- **No OCR.** Scanned PDFs and images inside documents yield no text. The material shows "No
  text layer was found. Scanned PDFs need OCR, which StudyLab does not provide."
- **No AI generation.** Flashcard candidates come only from the deterministic rules carried over
  from v0.1: `Term: definition` lines and `Q:` / `A:` pairs. The `model_provider` setting exists
  but only accepts `disabled`.
- **Original files are not in JSON exports.** Exports contain extracted text; server backups
  (operations.md) include the files.
- **Registration stays closed until the owner opens it.** v0.3.0 can register accounts, verify
  email, and reset passwords, but only when `STUDYLAB_REGISTRATION_MODE=open` and email delivery
  is configured ([identity.md](identity.md), [email.md](email.md)). The default remains closed.
  There is no multi-user sharing of a workspace.
- **Single host.** One API process and one worker. No horizontal scaling, and no
  high-availability PostgreSQL.
- **Backups stop writers briefly.** A consistent backup stops the API and worker for the
  duration of the dump (seconds at current sizes). Point-in-time recovery is not provided.
- **Login throttling** depends on the gateway sending a correct `X-Forwarded-For` and on
  `STUDYLAB_TRUSTED_PROXY` matching the gateway's source address. If they are wrong, all users
  share one address and one throttle bucket (a denial-of-service risk, not a bypass).
- **Inherited cosmetic issues** from the imported UI: some singular/plural labels ("1 cards"),
  and the 404 page keeps the generic title.
