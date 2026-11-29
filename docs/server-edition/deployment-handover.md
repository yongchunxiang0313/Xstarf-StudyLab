# Xstarf StudyLab v0.2.0 server edition — deployment handover to Project 01

StudyLab owns the images, the Compose manifest, and the operations scripts. Project 01 (Xstarf
Infrastructure) owns the EC2 host, DNS, TLS, the public gateway, SSH, scheduling, and placing
files on the host. StudyLab performs no AWS, DNS, SSH, or gateway changes.

| | |
| --- | --- |
| Public URL | `https://study.xstarf.ai` |
| Host | AWS EC2 t3.xlarge (4 vCPU, 16 GiB). The live address is an operator record, not part of this repository. |
| Gateway upstream | `http://127.0.0.1:18520` (the `web` container) |
| Release record | `release.json` and `SHA256SUMS` in `releases/v0.2.0/`. Checksums are also in `docs/releases/v0.2.0.md` |

v0.2.0 is a **stateful, multi-container** release. Unlike v0.1.0 (one stateless container), it
cannot be deployed by replacing a single container.

## 1. Capabilities the deployment executor must have

Project 01 must confirm each of these before the first deployment:

1. **Docker Engine ≥ 24 with Compose v2 ≥ 2.24** (`docker compose`, not `docker-compose` v1).
   Verified with Engine 29.1 and Compose 2.40.
2. **Multi-container Compose projects.** Run `docker compose -f server.compose.yaml up -d --wait`
   for the whole project (5 services, one of them a one-shot migration job). Do not
   start individual containers with `docker run`.
3. **Persistent named volumes that survive every deployment:** `xstarf-studylab-server-pgdata`
   and `xstarf-studylab-server-storage`. The executor must **never** run `docker compose down -v`,
   `docker volume prune`, or recreate these volumes. Losing them loses all user data.
4. **File-based secrets** in a host directory outside any Git checkout or artifact store. They
   are created once by `init-secrets.sh` and must be kept across deployments, because the
   database password is fixed when the volume is first initialized.
5. **Loading images from tarballs** (`docker load`). The StudyLab images are not in any registry,
   and the manifest uses `pull_policy: never` for them. PostgreSQL is pulled from Docker Hub by
   digest, or pre-loaded.
6. **Ordered startup with a migration gate.** Compose handles this through `depends_on`
   conditions; the executor must wait for `up --wait` to succeed and treat a non-zero exit as a
   failed deployment.
7. **Pre-deployment backup hook:** run `infrastructure/operations/backup.sh` before every upgrade,
   and abort the deployment if it fails.
8. **Scheduled backups and retention** (daily is recommended), plus copying them off the host
   (operations.md).
9. **Gateway** as described in section 6.
10. **Operator shell access** into the `api` container (`docker compose exec`) to create accounts.

## 2. Artifacts

| File | Purpose |
| --- | --- |
| `xstarf-studylab-api-image-0.2.0.tar.gz` | `xstarf-studylab/api:0.2.0`: API, migration job, and worker (same image) |
| `xstarf-studylab-web-image-0.2.0.tar.gz` | `xstarf-studylab/web:0.2.0`: SPA and `/api` reverse proxy (nginx-unprivileged) |
| `xstarf-studylab-server-0.2.0.tar.gz` | Deployment bundle: `infrastructure/deployment/compose/{server.compose.yaml, init-secrets.sh, production.env.example}`, `infrastructure/operations/*.sh`, `docs/server-edition/`, `DEPLOYMENT.md` (this file), and `VERSION` |
| `release.json` | Version, Git commit, image names and IDs, health endpoints |
| `SHA256SUMS` | Checksums of the four files above |

PostgreSQL image: `postgres:17-alpine@sha256:dc17045ccfd343b49600570ea734b9c4991cf1c3f3302e67df51e3b402dd55c4`.

Verify the image tarballs with `sha256sum -c SHA256SUMS` and, after `docker load`, check the
label `org.opencontainers.image.revision` against `release.json`. Image IDs can differ between
Docker image stores.

## 3. First installation

```sh
# On the host, as the deployment user, in for example /srv/xstarf-studylab
sha256sum -c SHA256SUMS
gunzip -c xstarf-studylab-api-image-0.2.0.tar.gz | docker load
gunzip -c xstarf-studylab-web-image-0.2.0.tar.gz | docker load
docker pull postgres:17-alpine@sha256:dc17045ccfd343b49600570ea734b9c4991cf1c3f3302e67df51e3b402dd55c4
tar -xzf xstarf-studylab-server-0.2.0.tar.gz && cd xstarf-studylab-server-0.2.0
cp infrastructure/deployment/compose/production.env.example production.env    # review values
set -a; . ./production.env; set +a
infrastructure/deployment/compose/init-secrets.sh            # writes $STUDYLAB_SECRETS_PATH (mode 700)
C="docker compose -f infrastructure/deployment/compose/server.compose.yaml"
$C up -d --wait                                              # postgres -> migrate -> api, worker -> web
$C exec api python -m api.cli create-user owner@xstarf.ai --name "Owner"   # owner account (password prompt)
curl -fsS http://127.0.0.1:18520/api/health/ready
```

**Migration procedure.** The `migrate` service runs `alembic upgrade head` on every `up`. It is
idempotent, runs before the API and worker start, and the API and worker do not start if it
fails. A manual run looks like this: `$C run --rm migrate`. Readiness (`/api/health/ready`)
returns 503 until the schema matches the version of the running code.

## 4. Environment reference

Set these in `production.env`; none of them is a secret.

| Variable | Default | Meaning |
| --- | --- | --- |
| `STUDYLAB_VERSION` | `0.2.0` | Image tag for `api` and `web` |
| `STUDYLAB_INSTANCE` | `xstarf-studylab-server` | Compose project name and prefix for volume and network names |
| `STUDYLAB_SECRETS_PATH` | `<checkout>/var/secrets` | **Absolute** path of the secrets directory |
| `STUDYLAB_BIND_ADDRESS` | `127.0.0.1` | Host address of the published web port. Keep it on loopback |
| `STUDYLAB_SERVER_PORT` | `18520` | Published web port |
| `STUDYLAB_ALLOWED_ORIGINS` | `[]` | JSON list. Production: `["https://study.xstarf.ai"]` |
| `STUDYLAB_SESSION_COOKIE_SECURE` | `true` | Keep `true`; HTTPS is required |
| `STUDYLAB_REGISTRATION_MODE` | `closed` | `closed`: only the operator creates accounts. `open` allows public sign-up |
| `STUDYLAB_TRUSTED_PROXY` | `10.231.53.1` | Source address of the gateway's connections as seen by `web` (gateway address of the public network) |
| `STUDYLAB_PUBLIC_SUBNET` | `10.231.53.0/28` | Network of the published web port |
| `STUDYLAB_EDGE_SUBNET` | `10.231.52.0/28` | Internal web↔API network |
| `STUDYLAB_EDGE_WEB_ADDRESS` | `10.231.52.10` | Fixed address of `web` on the edge network; the only address the API trusts for forwarded headers |

Change the subnets only if they collide with existing networks on the host, and keep the derived
addresses consistent. Application limits have safe built-in defaults (uploads 20 MB, quota
200 MB per account, sessions 7 days idle and 30 days absolute, 10 sign-in failures per email and
50 per address per 15 minutes). They are documented in `infrastructure/config.py` and do not
need to be set.

**Secrets** (created by `init-secrets.sh`, mounted as Compose secrets, never passed in
environment variables): `postgres_password` and `studylab_database_url`.

## 5. Resources

| Service | Memory limit | CPU limit | Measured idle |
| --- | --- | --- | --- |
| postgres | 512 MiB | — | ~30 MiB |
| api | 512 MiB | 1.0 | ~70 MiB |
| worker | 1 GiB (extraction child capped at 768 MiB) | 1.0 | ~50 MiB |
| web | 64 MiB | 0.5 | ~25 MiB |
| **Total** | **≈ 2.1 GiB maximum** | | ≈ 180 MiB |

Disk:
- Images: about 0.9 GB in total (API 386 MB, web 83 MB, PostgreSQL 424 MB).
- Database: about 50 MB when empty, growing slowly with use.
- Files: up to 200 MB per account (quota). Plan for the number of accounts × 200 MB, plus the
  same again for local backups.
- Logs: at most 30 MB per container.

The t3.xlarge is ample. Note that t3 instances are burstable: sustained extraction of large
PDFs consumes CPU credits.

## 6. Gateway and HTTPS requirements

- Serve `https://study.xstarf.ai` with a valid certificate. Redirect HTTP to HTTPS. HSTS is
  recommended. DNS: an `A` record for `study.xstarf.ai` pointing at the host address held by the operator (Project 01).
- Proxy **all paths** of the hostname to `http://127.0.0.1:18520`. The SPA and the API share one
  origin; do not route `/api` elsewhere, and do not serve the app under a sub-path.
- Preserve the `Host` header (`study.xstarf.ai`). CSRF protection compares `Origin` with
  `STUDYLAB_ALLOWED_ORIGINS` and `Host`.
- **Append the client address to `X-Forwarded-For`** (nginx: `$proxy_add_x_forwarded_for`;
  Caddy and Traefik do this by default). StudyLab uses only the last entry, and only when the
  connection comes from `STUDYLAB_TRUSTED_PROXY`.
- The gateway must connect from the host itself (as a host process, or a container using host
  networking), so that its connections arrive at `web` from the public network's gateway address
  `10.231.53.1`. If it connects differently (for example from another Docker network), set
  `STUDYLAB_TRUSTED_PROXY` to the address `web` actually sees. Check with
  `tests/server/security-checks.sh` on staging or with the access log of `web`.
- Request body limit of **at least 21 MB**, and read/send timeouts of at least **120 s**
  (uploads and backup imports). Response buffering may stay on; request streaming is preferred.
- Do not cache `/api/*` (responses are `no-store`), and do not strip `Set-Cookie`,
  `Content-Security-Policy`, or `Content-Disposition`.
- No WebSockets and no sticky sessions are needed.
- Never expose ports 5432 or 8000. They are not published by the manifest.

## 7. Health checks and smoke test

| Check | Expect |
| --- | --- |
| `curl -fsS https://study.xstarf.ai/healthz` | `ok` |
| `curl -fsS https://study.xstarf.ai/api/health` | `{"status":"ok"}` |
| `curl -fsS https://study.xstarf.ai/api/health/ready` | `{"status":"ok","checks":{"database":"ok","migration":"0001","storage":"ok"}}` |
| `curl -s -o /dev/null -w '%{http_code}' https://study.xstarf.ai/api/v1/workspace` | `401` |
| `curl -sI https://study.xstarf.ai/ \| grep -i content-security-policy` | present |
| Browser: sign in as the owner, create a course, upload a small PDF, reload | data persists, PDF shows "characters extracted" |

`tests/server/smoke.sh` and `tests/server/security-checks.sh` (in the source repository) are for
development and staging only. They create test accounts and failed sign-ins. **Do not run them
against production.**

## 8. Backup, restore, upgrade, rollback

See [operations.md](operations.md). In summary:
- **Backup:** `infrastructure/operations/backup.sh /srv/xstarf-studylab/backups` (database dump,
  files, and inventory with checksums; the API is paused for seconds).
- **Verify a backup:** `infrastructure/operations/restore-drill.sh <backup>` (an isolated
  instance on port 18529, removed afterwards).
- **Upgrade:** take a backup, `docker load` the new images, set `STUDYLAB_VERSION`, then
  `up -d --wait`.
- **Rollback:** if the schema is unchanged, use the previous `STUDYLAB_VERSION`. Otherwise
  restore the pre-upgrade backup into a new instance.
- **Database schema in v0.2.0:** Alembic revision `0001` (the first schema).

## 9. Relationship to v0.1.0-local-first

v0.1.0 stays a valid, separately released artifact (a static, stateless container). If v0.1.0 is
currently serving `study.xstarf.ai`, replacing it with v0.2.0 at the **same hostname** lets users
import their browser data into their new accounts (Settings → "Data saved in this browser").
Users without an account see only the sign-in screen, because accounts are operator-created.
Rolling back from v0.2.0 to v0.1.0 is possible at any time, since v0.1.0 does not touch the
server data, but users then see only their browser copies.
